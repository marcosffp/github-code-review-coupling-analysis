"""Etapa ``validate-diff-local``: o gate da extração local ao diff (protocolo 7.9, G2, G5, G6)."""

from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from revarq.application.diff_local_report import render_diff_local_summary
from revarq.application.parallel_groups import merge_summaries, run_groups
from revarq.application.pr_edge_job import PullRequestEdgeJob
from revarq.application.roster import RepositoryRoster
from revarq.application.skip_policy import SkipPolicy
from revarq.application.stage_options import StageOptions
from revarq.application.unit_of_work import RunSummary
from revarq.domain.errors import PermanentError, TransientError
from revarq.domain.models.diff_local_record import DiffLocalRecord, DiffLocalStatus
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.import_edges import OutEdges
from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.sha import Sha
from revarq.domain.models.size_band import SizeBand, size_band
from revarq.domain.rules.diff_local_comparison import EdgeComparison, compare_extractions
from revarq.domain.rules.snapshot_graph_builder import build_snapshot_graph
from revarq.domain.sampling.gate_sample import GateCandidate, select_gate_sample
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.ports.commit_diff_lister import CommitDiffLister
from revarq.ports.diff_import_extractor import DiffImportExtractor
from revarq.ports.frozen_layout_source import FrozenLayoutSource
from revarq.ports.progress_store import ProgressStore
from revarq.ports.rename_resolver import RenameResolver
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.run_logger import RunLogger
from revarq.ports.snapshot_extractor import SnapshotExtractor
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["STAGE", "ValidateDiffLocal"]

STAGE: Final = "validate-diff-local"
_WINDOW_PLACEHOLDER: Final = 1  # o grafo do snapshot exige uma janela; aqui ela não é usada
_CACHED_COMMITS: Final = 2
_REASON_PULL_REQUESTS: Final = 3


type _Key = tuple[RepoId, int]


@dataclass(frozen=True, slots=True)
class _Sampled:
    job: PullRequestEdgeJob
    band: SizeBand
    rows: tuple[PullRequestFileRecord, ...]


@dataclass(frozen=True, slots=True)
class _RepositoryPlan:
    repo: RepoId
    language: Language
    sampled: tuple[_Sampled, ...]


class _FullEdges:
    """Arestas medidas da extração completa de um commit, com as dos dois últimos guardadas.

    O commit de merge de um PR costuma ser o pai do seguinte, e a etapa processa os PRs na ordem
    do merge, então guardar os últimos evita refazer o checkout e a extração mais pesados.
    """

    def __init__(
        self,
        repo: RepoId,
        layout: FrozenLayout,
        checkout: RepositoryCheckout,
        extractor: SnapshotExtractor,
    ) -> None:
        self._repo = repo
        self.layout = layout
        self._checkout = checkout
        self._extractor = extractor
        self._cache: OrderedDict[str, frozenset[FileEdge]] = OrderedDict()
        self.root: Path | None = None

    def of(self, sha: Sha) -> frozenset[FileEdge]:
        """Arestas medidas do commit: checkout, extração completa e filtro do grafo do snapshot."""
        cached = self._cache.get(sha.value)
        if cached is not None:
            self._cache.move_to_end(sha.value)
            return cached
        root = self._checkout.checkout(self._repo, sha)
        files = self._checkout.tracked_files(root)
        extraction = self._extractor.extract(root, files)
        graph = build_snapshot_graph(
            self._repo, _WINDOW_PLACEHOLDER, extraction, files, self.layout
        )
        edges = frozenset(FileEdge(row.source_file, row.target_file) for row in graph.edges)
        self.root = root
        self._cache[sha.value] = edges
        while len(self._cache) > _CACHED_COMMITS:
            self._cache.popitem(last=False)
        return edges


class ValidateDiffLocal:
    """Concordância entre a extração local ao diff e a extração completa, por PR sorteado.

    Sorteia, por linguagem, ``size`` PRs entre os que têm ``pr_arestas`` com ``status = ok`` e
    ``janela_fixa``, estratificados por janela fixa e faixa de tamanho (``pr_dados``), com a
    semente do estudo. Para cada PR sorteado: checkout do pai e do merge, extração **completa**
    pela ferramenta real da linguagem, layout congelado aplicado, e a comparação com as arestas
    locais restritas às origens alteradas (veja ``compare_extractions``). Confere também que a
    lista de ``git diff --name-only pai merge`` é a de ``pr_arquivos`` (G2) e anota o método de
    merge. O GraphQL não informa o caminho anterior de um arquivo renomeado: nos PRs com arquivo
    ``renamed`` sem ele, o par de caminhos vem do git (``git diff -M``), o mesmo da etapa
    ``extract-pr-edges``, e só então a lista do PR (caminho novo e antigo) é comparada. Se o git
    não responde, o PR vira linha ``falha``.

    As arestas locais **não** são lidas de ``pr_arestas``, que guarda só contagens: são
    recalculadas aqui com o mesmo ``DiffImportExtractor`` da etapa ``extract-pr-edges``, para os
    poucos PRs sorteados.

    A unidade é o repositório (também o grupo de paralelismo, uma pasta de trabalho do git por
    repositório). O sorteio é global, sobre todos os repositórios aceitos, e só depois ``--only``
    escolhe quais rodar, então o resultado de um repositório não depende de quais foram pedidos.
    Repositório sem PR sorteado não é unidade. Um PR que falha vira linha ``falha`` e o repositório
    fica ``falha`` no checkpoint (as linhas ficam gravadas); a retomada pula os ``ok``.

    Ao fim grava o resumo por linguagem e repositório com todas as linhas guardadas.
    """

    def __init__(  # noqa: PLR0913 - uma porta por dependência da etapa
        self,
        *,
        roster_reader: RecordReader[RepositoryRecord],
        pull_request_reader: RecordReader[PullRequestRecord],
        file_reader: RecordReader[PullRequestFileRecord],
        edge_reader: RecordReader[PullRequestEdgeRecord],
        layouts: FrozenLayoutSource,
        checkout: RepositoryCheckout,
        extractors: Callable[[Language], SnapshotExtractor],
        local_extractor: DiffImportExtractor,
        diff_lister: CommitDiffLister,
        rename_resolver: RenameResolver,
        rows_reader: RecordReader[DiffLocalRecord],
        rows_writer: RecordWriter[DiffLocalRecord],
        progress: ProgressStore,
        logger: RunLogger,
        sampler: SeededSampler,
        size: int,
        summary_writer: Callable[[str], None],
    ) -> None:
        self._roster_reader = roster_reader
        self._pull_request_reader = pull_request_reader
        self._file_reader = file_reader
        self._edge_reader = edge_reader
        self._layouts = layouts
        self._checkout = checkout
        self._extractors = extractors
        self._local = local_extractor
        self._diff_lister = diff_lister
        self._rename_resolver = rename_resolver
        self._rows_reader = rows_reader
        self._rows_writer = rows_writer
        self._progress = progress
        self._logger = logger
        self._sampler = sampler
        self._size = size
        self._summary_writer = summary_writer

    def run(self, options: StageOptions) -> RunSummary:
        """Mede os PRs sorteados dos repositórios que ``options`` seleciona."""
        plans = [plan for plan in self._plans() if options.selects(plan.repo)]
        policy = options.skip_policy(self._progress)
        outcomes = run_groups(
            plans,
            lambda plan: self._run_repository(plan, policy),
            options.jobs,
            name=f"revarq-{STAGE}",
        )
        self._write_summary()
        return merge_summaries(outcomes)

    def _plans(self) -> list[_RepositoryPlan]:
        roster = RepositoryRoster(self._roster_reader.read_all())
        languages = {record.repo_id: record.language for record in roster.accepted()}
        pool = self._candidates(languages)
        by_repo: dict[RepoId, list[_Sampled]] = {}
        for language in sorted(set(languages.values())):
            candidates = [
                GateCandidate(key[0], key[1], item.job.pr.fixed_window or 0, item.band)
                for key, item in pool.items()
                if languages[key[0]] is language
            ]
            sampler = self._sampler.derive(f"diff-local:{language.value}")
            for chosen in select_gate_sample(candidates, self._size, sampler):
                by_repo.setdefault(chosen.repo, []).append(pool[(chosen.repo, chosen.pr_id)])
        return [
            _RepositoryPlan(repo, languages[repo], _in_merge_order(items))
            for repo, items in sorted(by_repo.items(), key=lambda entry: entry[0].value)
        ]

    def _candidates(self, languages: Mapping[RepoId, Language]) -> dict[_Key, _Sampled]:
        """PRs elegíveis: ``pr_arestas`` ``ok``, janela fixa e arquivo de produção."""
        measured = {
            (row.repo_id, row.pr_id)
            for row in self._edge_reader.read_all()
            if row.status is PrEdgeStatus.OK
        }
        listed = _files_by_pull_request(self._file_reader.read_all())
        pool: dict[_Key, _Sampled] = {}
        for pr in self._pull_request_reader.read_all():
            key = (pr.repo_id, pr.pr_id)
            if pr.repo_id in languages and pr.fixed_window is not None and key in measured:
                item = _sampled(pr, listed.get(key, ()))
                if item is not None:
                    pool[key] = item
        return pool

    def _run_repository(self, plan: _RepositoryPlan, policy: SkipPolicy) -> RunSummary:
        unit = plan.repo.value
        if policy.should_skip(STAGE, unit):
            return RunSummary((), (unit,), ())
        try:
            full = self._full_edges(plan)
        except (TransientError, PermanentError) as error:
            self._record_failure(unit, str(error))
            return RunSummary((), (), (unit,))
        records = [self._measure(plan, full, item) for item in plan.sampled]
        repo = plan.repo
        self._rows_writer.replace_matching(lambda row: row.repo_id == repo, records)
        failures = [record for record in records if record.status is DiffLocalStatus.FAILURE]
        if failures:
            self._record_failure(unit, _failure_reason(failures, len(records)))
            return RunSummary((), (), (unit,))
        self._progress.mark(STAGE, unit, ProgressStatus.OK)
        return RunSummary((unit,), (), ())

    def _full_edges(self, plan: _RepositoryPlan) -> _FullEdges:
        layout = self._layouts.layout_of(plan.repo, plan.language)
        return _FullEdges(plan.repo, layout, self._checkout, self._extractors(plan.language))

    def _measure(self, plan: _RepositoryPlan, full: _FullEdges, item: _Sampled) -> DiffLocalRecord:
        try:
            return self._compare(plan, full, item)
        except (TransientError, PermanentError) as error:
            return _failed_record(plan, item, str(error))

    def _compare(self, plan: _RepositoryPlan, full: _FullEdges, item: _Sampled) -> DiffLocalRecord:
        parent, merge = item.job.pr.parent_sha, item.job.pr.merge_commit_sha
        before = full.of(parent)
        after = full.of(merge)
        root = full.root
        if root is None:
            raise PermanentError(f"{plan.repo.value}: no checkout was made")
        renames = self._renames(root, item)
        job = item.job.with_previous_paths(renames)
        local = self._local.extract_many(
            root, {parent.value: job.parent_paths(), merge.value: job.merge_paths()}
        )
        local_before = _edges(local[parent.value], parent.value)
        local_after = _edges(local[merge.value], merge.value)
        result = compare_extractions(
            full.layout,
            local_before=local_before,
            local_after=local_after,
            full_before=before,
            full_after=after,
            changed_before=job.parent_paths(),
            changed_after=job.merge_paths(),
        )
        diff_paths = self._diff_lister.changed_paths(root, parent.value, merge.value)
        return _measured_record(plan, item, result, diff_paths, _pr_paths(item.rows, renames))

    def _renames(self, root: Path, item: _Sampled) -> Mapping[str, str]:
        """Pares novo -> antigo do git, só se algum arquivo do PR foi renomeado sem o antigo."""
        if not any(_lacks_previous_path(row) for row in item.rows):
            return {}
        pr = item.job.pr
        return self._rename_resolver.renames(root, pr.parent_sha.value, pr.merge_commit_sha.value)

    def _write_summary(self) -> None:
        rows = self._rows_reader.read_all()
        if rows:
            self._summary_writer(render_diff_local_summary(rows))

    def _record_failure(self, unit: str, reason: str) -> None:
        self._logger.failure(unit, reason)
        self._progress.mark(STAGE, unit, ProgressStatus.FAILURE, reason)


def _sampled(pr: PullRequestRecord, rows: Sequence[PullRequestFileRecord]) -> _Sampled | None:
    """O PR como candidato, ou ``None`` se não tem arquivo de produção alterado."""
    production = tuple(sorted((row for row in rows if row.is_production), key=_path_of))
    if not production:
        return None
    return _Sampled(PullRequestEdgeJob(pr, production), size_band(pr.changed_lines), tuple(rows))


def _path_of(row: PullRequestFileRecord) -> str:
    return row.path


def _files_by_pull_request(
    rows: Sequence[PullRequestFileRecord],
) -> dict[_Key, list[PullRequestFileRecord]]:
    grouped: dict[_Key, list[PullRequestFileRecord]] = {}
    for row in rows:
        grouped.setdefault((row.repo_id, row.pr_id), []).append(row)
    return grouped


def _lacks_previous_path(row: PullRequestFileRecord) -> bool:
    return row.status is FileStatus.RENAMED and row.previous_path is None


def _pr_paths(rows: Sequence[PullRequestFileRecord], renames: Mapping[str, str]) -> frozenset[str]:
    """Caminhos do PR: o novo e, nas renomeações, o antigo (o diff sem renomeação lista os dois).

    O antigo é o de ``pr_arquivos`` ou, se faltar, o que o git informa para o caminho novo.
    """
    paths = {row.path for row in rows}
    for row in rows:
        previous = row.previous_path
        if previous is None and row.status is FileStatus.RENAMED:
            previous = renames.get(row.path)
        if previous is not None:
            paths.add(previous)
    return frozenset(paths)


def _in_merge_order(items: Sequence[_Sampled]) -> tuple[_Sampled, ...]:
    """Ordem de merge: o commit de merge de um PR costuma ser o pai do seguinte."""
    return tuple(sorted(items, key=lambda item: (item.job.pr.merged_at, item.job.pr.pr_id)))


def _edges(per_file: Mapping[str, OutEdges], commit: str) -> list[FileEdge]:
    problems = [f"{path}: {out.error}" for path, out in sorted(per_file.items()) if out.error]
    if problems:
        raise PermanentError(f"cannot read a changed file at {commit}: {'; '.join(problems[:3])}")
    return [edge for out in per_file.values() for edge in out.edges()]


def _failure_reason(failures: Sequence[DiffLocalRecord], total: int) -> str:
    shown = "; ".join(f"#{row.pr_id}: {row.reason}" for row in failures[:_REASON_PULL_REQUESTS])
    more = len(failures) - _REASON_PULL_REQUESTS
    suffix = f" (and {more} more)" if more > 0 else ""
    return f"{len(failures)} of {total} sampled pull requests failed: {shown}{suffix}"


def _measured_record(
    plan: _RepositoryPlan,
    item: _Sampled,
    comparison: EdgeComparison,
    diff_paths: frozenset[str],
    pr_paths: frozenset[str],
) -> DiffLocalRecord:
    pr = item.job.pr
    return DiffLocalRecord(
        repo_id=plan.repo,
        pr_id=pr.pr_id,
        language=plan.language,
        fixed_window=pr.fixed_window or 0,
        size_band=item.band,
        merge_method=pr.merge_method,
        status=DiffLocalStatus.OK,
        reason=None,
        local_edges=comparison.local_edges,
        full_edges=comparison.full_edges,
        only_local=comparison.only_local,
        only_full=comparison.only_full,
        agreement=comparison.agreement,
        local_churn=comparison.local_churn,
        full_churn=comparison.full_churn,
        outside_diff_edges=comparison.outside_diff_edges,
        diff_files=len(diff_paths),
        pr_files=len(pr_paths),
        file_list_matches=diff_paths == pr_paths,
    )


def _failed_record(plan: _RepositoryPlan, item: _Sampled, reason: str) -> DiffLocalRecord:
    pr = item.job.pr
    return DiffLocalRecord(
        repo_id=plan.repo,
        pr_id=pr.pr_id,
        language=plan.language,
        fixed_window=pr.fixed_window or 0,
        size_band=item.band,
        merge_method=pr.merge_method,
        status=DiffLocalStatus.FAILURE,
        reason=reason,
        local_edges=None,
        full_edges=None,
        only_local=None,
        only_full=None,
        agreement=None,
        local_churn=None,
        full_churn=None,
        outside_diff_edges=None,
        diff_files=None,
        pr_files=None,
        file_list_matches=None,
    )
