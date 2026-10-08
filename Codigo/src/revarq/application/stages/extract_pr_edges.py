"""Etapa ``extract-pr-edges``: respostas de acoplamento em camadas por PR (protocolo 6.3, 7.9)."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from time import perf_counter
from typing import Final

from revarq.application.parallel_groups import merge_summaries, run_groups
from revarq.application.pr_edge_calculator import Extracted, PrEdgeCalculator, Unreadable
from revarq.application.pr_edge_job import PullRequestEdgeJob
from revarq.application.roster import RepositoryRoster
from revarq.application.skip_policy import SkipPolicy
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary
from revarq.domain.errors import PermanentError, TransientError
from revarq.domain.models.import_edges import OutEdges
from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.ports.commit_file_lister import CommitFileLister
from revarq.ports.diff_import_extractor import DiffImportExtractor
from revarq.ports.frozen_layout_builder import FrozenLayoutBuilder
from revarq.ports.progress_store import ProgressStore
from revarq.ports.rename_resolver import RenameResolver
from revarq.ports.run_logger import RunLogger
from revarq.ports.snapshot_tree import SnapshotTreeSource
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["BATCH_SIZE", "STAGE", "ExtractPrEdges"]

STAGE: Final = "extract-pr-edges"
BATCH_SIZE: Final = 50
_MILLISECONDS: Final = 1000

type _Outcome = Extracted | Unreadable


@dataclass(frozen=True, slots=True)
class _RepositoryPlan:
    repo: RepoId
    language: Language
    jobs: tuple[PullRequestEdgeJob, ...]


@dataclass(frozen=True, slots=True)
class _Context:
    repo_dir: Path
    calculator: PrEdgeCalculator


class ExtractPrEdges:
    """Churn de arestas por PR, com extração local ao diff, uma unidade por PR.

    A unidade é ``owner__name#número`` e o grupo de paralelismo é o repositório (uma pasta de
    trabalho do git por repositório). Para cada PR de ``pr_dados`` com ``janela_fixa``, lê as
    arestas de saída dos seus arquivos de produção alterados no commit pai e no de merge (os
    mesmos de ``pr_dados``, o pai é o primeiro pai do merge), aplica o layout congelado nas duas
    pontas de cada aresta, grava a linha de ``pr_arestas`` e preenche ``cria_ou_remove_modulo``
    de ``pr_dados``.

    Os PRs de um repositório são processados em lotes: os dois commits de todos os PRs do lote
    vão num só pedido à extração (um processo de leitura de objetos), e o lote é gravado de uma
    vez. Se o pedido do lote falha (commit ausente do clone, história truncada), cada PR é
    refeito sozinho e só o PR que falha ganha ``status = falha`` com o motivo; nenhum PR derruba
    o repositório. A retomada pula os PRs já ``ok`` no checkpoint (inclusive os
    ``sem_arquivos_de_producao``).

    O GraphQL não informa o caminho anterior de um arquivo renomeado, então ``caminho_anterior``
    de ``pr_arquivos`` vem vazio. Para os PRs com arquivo ``renamed`` sem ele, o caminho antigo é
    pedido ao git (``git diff -M`` entre os dois commits) e usado só em memória, para ler o
    arquivo antigo no commit pai; ``pr_arquivos`` não é regravada. Se o git não responde, ou não
    detecta a renomeação (limiar padrão de 50% de semelhança), o PR segue como antes (o arquivo
    renomeado conta como adicionado) e o log traz uma nota com o motivo.

    O layout vem do último snapshot (o mesmo de ``define-modules``), reconstruído uma vez por
    repositório; o clone é o do checkout desse snapshot.
    """

    def __init__(  # noqa: PLR0913 - uma porta por dependência da etapa
        self,
        *,
        roster_reader: RecordReader[RepositoryRecord],
        pull_request_reader: RecordReader[PullRequestRecord],
        file_reader: RecordReader[PullRequestFileRecord],
        snapshot_trees: SnapshotTreeSource,
        builder_for: Callable[[Language], FrozenLayoutBuilder],
        extractor: DiffImportExtractor,
        commit_files: CommitFileLister,
        rename_resolver: RenameResolver,
        edges_writer: RecordWriter[PullRequestEdgeRecord],
        pull_request_writer: RecordWriter[PullRequestRecord],
        progress: ProgressStore,
        logger: RunLogger,
        batch_size: int = BATCH_SIZE,
        timer: Callable[[], float] = perf_counter,
    ) -> None:
        self._roster_reader = roster_reader
        self._pull_request_reader = pull_request_reader
        self._file_reader = file_reader
        self._snapshot_trees = snapshot_trees
        self._builder_for = builder_for
        self._extractor = extractor
        self._commit_files = commit_files
        self._rename_resolver = rename_resolver
        self._edges_writer = edges_writer
        self._pull_request_writer = pull_request_writer
        self._progress = progress
        self._logger = logger
        self._batch_size = batch_size
        self._timer = timer

    def run(self, options: StageOptions) -> RunSummary:
        """Processa os PRs dos repositórios aceitos que ``options`` seleciona.

        Com ``jobs`` > 1 os repositórios rodam em paralelo e os PRs de um repositório seguem em
        série, em lotes; o resultado é o mesmo de ``jobs`` = 1.
        """
        plans = self._plans(options)
        policy = options.skip_policy(self._progress)
        outcomes = run_groups(
            plans,
            lambda plan: self._run_repository(plan, policy),
            options.jobs,
            name=f"revarq-{STAGE}",
        )
        return merge_summaries(outcomes)

    def _plans(self, options: StageOptions) -> list[_RepositoryPlan]:
        roster = RepositoryRoster(self._roster_reader.read_all())
        languages = {
            record.repo_id: record.language
            for record in roster.accepted()
            if options.selects(record.repo_id)
        }
        files = _production_files(self._file_reader.read_all())
        by_repo: dict[RepoId, list[PullRequestEdgeJob]] = {repo: [] for repo in languages}
        for pr in self._pull_request_reader.read_all():
            if pr.fixed_window is not None and pr.repo_id in by_repo:
                job = PullRequestEdgeJob(pr, files.get((pr.repo_id, pr.pr_id), ()))
                by_repo[pr.repo_id].append(job)
        return [
            _RepositoryPlan(repo, languages[repo], _in_merge_order(jobs))
            for repo, jobs in sorted(by_repo.items(), key=lambda item: item[0].value)
            if jobs
        ]

    def _run_repository(self, plan: _RepositoryPlan, policy: SkipPolicy) -> RunSummary:
        skipped = tuple(job.unit for job in plan.jobs if policy.should_skip(STAGE, job.unit))
        done = frozenset(skipped)
        pending = [job for job in plan.jobs if job.unit not in done]
        if not pending:
            return RunSummary((), skipped, ())
        try:
            context = self._context(plan)
        except (TransientError, PermanentError) as error:
            return self._fail_all(pending, skipped, str(error))
        completed: list[str] = []
        failed: list[str] = []
        for batch in _batches(pending, self._batch_size):
            records = self._process(context, batch)
            self._save(plan.repo, batch, records)
            self._mark(records, completed, failed)
        return RunSummary(tuple(completed), skipped, tuple(failed))

    def _context(self, plan: _RepositoryPlan) -> _Context:
        with as_unit_error(plan.repo.value):
            tree = self._snapshot_trees.last_snapshot(plan.repo)
            layout = self._builder_for(plan.language).build(tree.root, tree.files)
        calculator = PrEdgeCalculator(layout, tree.root, self._commit_files)
        return _Context(tree.root, calculator)

    def _fail_all(
        self, pending: Sequence[PullRequestEdgeJob], skipped: tuple[str, ...], reason: str
    ) -> RunSummary:
        for job in pending:
            self._record_failure(job.unit, reason)
        return RunSummary((), skipped, tuple(job.unit for job in pending))

    def _process(
        self, context: _Context, batch: Sequence[PullRequestEdgeJob]
    ) -> list[PullRequestEdgeRecord]:
        calculator = context.calculator
        started = self._timer()
        batch = [self._with_renames(context.repo_dir, job) for job in batch]
        extractable = [job for job in batch if job.files]
        outcomes = self._extract(context.repo_dir, extractable)
        shared = self._elapsed_ms(started) // max(len(extractable), 1)
        records: list[PullRequestEdgeRecord] = []
        for job in batch:
            began = self._timer()
            outcome = outcomes.get(job.unit)
            if outcome is None:
                records.append(calculator.without_production_files(job, 0))
                continue
            if isinstance(outcome, Unreadable):
                records.append(calculator.failure(job, outcome.reason, shared))
            else:
                records.append(calculator.measure(job, outcome, shared + self._elapsed_ms(began)))
        return records

    def _with_renames(self, repo_dir: Path, job: PullRequestEdgeJob) -> PullRequestEdgeJob:
        """O PR com o caminho anterior dos renomeados, perguntado ao git; ou ele mesmo."""
        if not job.unresolved_renames():
            return job
        try:
            renames = self._rename_resolver.renames(repo_dir, job.parent_commit, job.merge_commit)
        except (TransientError, PermanentError) as error:
            self._note_unresolved(job, f"git could not answer ({error})")
            return job
        resolved = job.with_previous_paths(renames)
        if resolved.unresolved_renames():
            self._note_unresolved(resolved, "git did not detect them as renames")
        return resolved

    def _note_unresolved(self, job: PullRequestEdgeJob, why: str) -> None:
        files = ", ".join(job.unresolved_renames())
        self._logger.info(
            f"{job.unit}: renamed files without a previous path ({files}): {why}; "
            "they count as added only"
        )

    def _extract(self, repo_dir: Path, jobs: Sequence[PullRequestEdgeJob]) -> dict[str, _Outcome]:
        if not jobs:
            return {}
        try:
            results = self._extractor.extract_many(repo_dir, _requests(jobs))
        except (TransientError, PermanentError):
            return {job.unit: self._extract_alone(repo_dir, job) for job in jobs}
        return {job.unit: _slice(results, job) for job in jobs}

    def _extract_alone(self, repo_dir: Path, job: PullRequestEdgeJob) -> _Outcome:
        try:
            results = self._extractor.extract_many(repo_dir, _requests([job]))
        except (TransientError, PermanentError) as error:
            return Unreadable(
                f"cannot read the parent commit {job.parent_commit} or the merge commit "
                f"{job.merge_commit}: {error}"
            )
        return _slice(results, job)

    def _save(
        self,
        repo: RepoId,
        batch: Sequence[PullRequestEdgeJob],
        records: Sequence[PullRequestEdgeRecord],
    ) -> None:
        """Grava o lote: primeiro ``pr_arestas``, depois só as linhas de ``pr_dados`` que mudam."""
        ids = frozenset(record.pr_id for record in records)
        self._edges_writer.replace_matching(
            lambda row: row.repo_id == repo and row.pr_id in ids, records
        )
        updates = _module_mark_updates(batch, records)
        if updates:
            changed = frozenset(pr.pr_id for pr in updates)
            self._pull_request_writer.replace_matching(
                lambda pr: pr.repo_id == repo and pr.pr_id in changed, updates
            )

    def _mark(
        self, records: Sequence[PullRequestEdgeRecord], completed: list[str], failed: list[str]
    ) -> None:
        for record in records:
            unit = f"{record.repo_id.value}#{record.pr_id}"
            if record.status is PrEdgeStatus.FAILURE:
                self._record_failure(unit, record.reason or "failed")
                failed.append(unit)
            else:
                self._progress.mark(STAGE, unit, ProgressStatus.OK)
                completed.append(unit)

    def _record_failure(self, unit: str, reason: str) -> None:
        self._logger.failure(unit, reason)
        self._progress.mark(STAGE, unit, ProgressStatus.FAILURE, reason)

    def _elapsed_ms(self, started: float) -> int:
        return int((self._timer() - started) * _MILLISECONDS)


def _production_files(
    rows: Sequence[PullRequestFileRecord],
) -> dict[tuple[RepoId, int], tuple[PullRequestFileRecord, ...]]:
    grouped: dict[tuple[RepoId, int], list[PullRequestFileRecord]] = {}
    for row in rows:
        if row.is_production:
            grouped.setdefault((row.repo_id, row.pr_id), []).append(row)
    return {key: tuple(sorted(files, key=lambda file: file.path)) for key, files in grouped.items()}


def _in_merge_order(jobs: Sequence[PullRequestEdgeJob]) -> tuple[PullRequestEdgeJob, ...]:
    """Ordem de merge: o commit de merge de um PR costuma ser o pai do seguinte."""
    return tuple(sorted(jobs, key=lambda job: (job.pr.merged_at, job.pr.pr_id)))


def _batches(
    jobs: Sequence[PullRequestEdgeJob], size: int
) -> Iterator[Sequence[PullRequestEdgeJob]]:
    for start in range(0, len(jobs), size):
        yield jobs[start : start + size]


def _requests(jobs: Sequence[PullRequestEdgeJob]) -> dict[str, tuple[str, ...]]:
    """Commit -> caminhos: a união dos pedidos dos PRs que usam o commit (pai ou merge)."""
    wanted: dict[str, set[str]] = {}
    for job in jobs:
        wanted.setdefault(job.parent_commit, set()).update(job.parent_paths())
        wanted.setdefault(job.merge_commit, set()).update(job.merge_paths())
    return {commit: tuple(sorted(paths)) for commit, paths in sorted(wanted.items())}


def _slice(results: Mapping[str, Mapping[str, OutEdges]], job: PullRequestEdgeJob) -> Extracted:
    before = results[job.parent_commit]
    after = results[job.merge_commit]
    return Extracted(
        before={path: before[path] for path in job.parent_paths() if path in before},
        after={path: after[path] for path in job.merge_paths() if path in after},
    )


def _module_mark_updates(
    batch: Sequence[PullRequestEdgeJob], records: Sequence[PullRequestEdgeRecord]
) -> list[PullRequestRecord]:
    """As linhas de ``pr_dados`` cuja marca ``cria_ou_remove_modulo`` muda com o resultado."""
    marks = {record.pr_id: record.creates_or_removes_module for record in records}
    updates: list[PullRequestRecord] = []
    for job in batch:
        mark = marks[job.pr.pr_id]
        if mark is not None and mark != job.pr.creates_or_removes_module:
            updates.append(replace(job.pr, creates_or_removes_module=mark))
    return updates
