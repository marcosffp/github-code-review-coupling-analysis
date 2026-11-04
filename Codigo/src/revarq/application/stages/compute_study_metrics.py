"""Etapa ``compute-study-metrics``: as métricas v1.3 sobre os PRs gravados pelo funil.

Liga ao pipeline o que o documento v1.3 define na seção 6.3 e na 7.2:

- ``metricas_repositorio`` (RQ1): DR, TI, AR e NR de cada repositório aprovado, no período inteiro;
- ``metricas_pr_v13``: os quatro fatores de cada PR da população de ajuste, os ranks percentis, o
  SAR de 0 a 1 (média ponderada, pesos de ``[study.sar]``), a sensibilidade de média simples e o
  SAR residual;
- ``metricas_repo_janela`` (RQ4): ``x_k`` de cada repositório em cada uma das 13 janelas de 90 dias;
- ``metricas_confiabilidade_v13``: o ICC(1) e a confiabilidade ``R`` da regra 7.2.

A **população de ajuste** dos ranks é a do documento (6.3): PRs de autor humano, mesclados no
período, com ao menos um arquivo de produção, dos repositórios elegíveis a RQ2, RQ3 ou RQ4. É
fixada pela decisão do funil, antes de qualquer teste.
"""

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from revarq.application.funnel_v13.evidence import StructuralMeasures
from revarq.application.study_module_pairs import (
    PrObservation,
    module_pair_records,
    module_total_records,
)
from revarq.application.study_pull_requests import StoredPullRequest, rebuild_pull_requests
from revarq.application.study_structure import (
    DEFAULT_MIN_PARSED,
    SnapshotTables,
    StudyStructureInputs,
)
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision, Rq
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_commit_record import PullRequestCommitRecord
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.review_record import ReviewRecord
from revarq.domain.models.study_metrics_records import (
    ModulePairRecord,
    ModuleTotalRecord,
    PullRequestActivityRecord,
    ReliabilityRecord,
    RepositoryReviewRecord,
    RepositoryWindowRecord,
)
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.study.calendar import StudyCalendar
from revarq.domain.study.pr_activity import PrActivity, pr_activity
from revarq.domain.study.reliability import center_by_repository, reliability
from revarq.domain.study.repository_metrics import repository_metrics
from revarq.domain.study.reviews import is_human_author
from revarq.domain.study.sar import SarRanks, sar_ranks, weighted_sar
from revarq.domain.study.sar_weights import EQUAL_SAR_WEIGHTS, SarWeights
from revarq.domain.study.windows import growth_by_window, window_exposures
from revarq.ports.frozen_layout_source import FrozenLayoutSource
from revarq.ports.regression_residuals import RegressionResiduals
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["ComputeStudyMetrics", "StudyMetricsInputs", "StudyMetricsOutputs", "StudyMetricsRules"]

_CONSOLIDATE_FIRST: Final = "run revarq-consolidate first; run revarq-validate"
_NO_DECISIONS: Final = "no funnel decision found; run revarq-select-repos first"
_RQ4_SCOPE: Final = "rq4"
_MIN_PRS_FOR_RESIDUAL: Final = 2


@dataclass(frozen=True, slots=True)
class StudyMetricsInputs:
    """Leitores dos consolidados e as decisões do funil (que ficam por integrante)."""

    repositories: RecordReader[RepositoryRecord]
    pull_requests: RecordReader[PullRequestRecord]
    files: RecordReader[PullRequestFileRecord]
    reviews: RecordReader[ReviewRecord]
    inline_comments: RecordReader[InlineCommentRecord]
    conversation_comments: RecordReader[ConversationCommentRecord]
    commits: RecordReader[PullRequestCommitRecord]
    decisions: Callable[[], Sequence[FunnelDecisionRecord]]
    structures: Callable[[], Mapping[RepoId, StructuralMeasures]]
    snapshots: StudyStructureInputs | None = None
    metadata: Callable[[], Mapping[RepoId, RepositoryMetadata]] = dict
    layouts: FrozenLayoutSource | None = None


@dataclass(frozen=True, slots=True)
class StudyMetricsOutputs:
    repositories: RecordWriter[RepositoryReviewRecord]
    pull_requests: RecordWriter[PullRequestActivityRecord]
    windows: RecordWriter[RepositoryWindowRecord]
    reliability: RecordWriter[ReliabilityRecord]
    module_pairs: RecordWriter[ModulePairRecord] | None = None
    module_totals: RecordWriter[ModuleTotalRecord] | None = None


@dataclass(frozen=True, slots=True)
class StudyMetricsRules:
    """O que vem da configuração congelada: calendário, pesos, ``n_min`` e quem é bot."""

    calendar: StudyCalendar
    weights: SarWeights
    n_min: int
    bots: BotDetector
    ai_agents: AiAgentDetector
    min_parsed_ratio: float = DEFAULT_MIN_PARSED


@dataclass(frozen=True, slots=True)
class _Scored:
    stored: StoredPullRequest
    activity: PrActivity
    ranks: SarRanks
    sar: float
    sar_equal: float
    window: int | None
    modules: int


class ComputeStudyMetrics:
    """Lê os consolidados e grava as quatro tabelas por inteiro (``overwrite``), de forma
    determinística: as mesmas entradas dão os mesmos bytes.

    Sem PRs consolidados ou sem decisões do funil a etapa recusa (``ContractViolation``): sem
    elas a população de ajuste dos ranks não existe, e adivinhá-la mudaria o SAR.
    """

    def __init__(
        self,
        inputs: StudyMetricsInputs,
        outputs: StudyMetricsOutputs,
        rules: StudyMetricsRules,
        regression: RegressionResiduals,
        logger: RunLogger,
    ) -> None:
        self._inputs = inputs
        self._outputs = outputs
        self._rules = rules
        self._regression = regression
        self._logger = logger

    def run(self) -> None:
        inputs = self._inputs
        records = inputs.pull_requests.read_all()
        decisions = {d.repo_id: d for d in inputs.decisions()}
        if not records:
            raise ContractViolation(_CONSOLIDATE_FIRST)
        if not decisions:
            raise ContractViolation(_NO_DECISIONS)
        languages = {
            r.repo_id: r.language
            for r in inputs.repositories.read_all()
            if r.status is RepositoryStatus.STARTER
        }
        stored = rebuild_pull_requests(
            [r for r in records if r.repo_id in languages],
            inputs.files.read_all(),
            inputs.reviews.read_all(),
            inputs.inline_comments.read_all(),
            inputs.conversation_comments.read_all(),
            inputs.commits.read_all(),
        )
        self._outputs.repositories.overwrite(self._repository_rows(stored, languages))
        scored = self._score(stored, _structural_repositories(decisions), languages)
        rows = self._pull_request_rows(scored, languages)
        self._outputs.pull_requests.overwrite(rows)
        tables = self._snapshot_tables()
        windows = self._window_rows(scored, languages, decisions, inputs.structures(), tables)
        self._outputs.windows.overwrite(windows)
        self._write_module_pairs(scored, languages, decisions, tables)
        self._outputs.reliability.overwrite([self._reliability(scored, decisions)])
        self._logger.info(
            f"study metrics: {len(languages)} repositories, {len(rows)} pull requests scored"
        )

    def _snapshot_tables(self) -> SnapshotTables | None:
        """As tabelas dos 15 snapshots, se a etapa de snapshots do calendário já rodou."""
        source = self._inputs.snapshots
        if source is None:
            return None
        tables = SnapshotTables(source, self._logger, self._rules.min_parsed_ratio)
        tables.load()
        return tables

    def _write_module_pairs(
        self,
        scored: Sequence[_Scored],
        languages: dict[RepoId, Language],
        decisions: dict[RepoId, FunnelDecisionRecord],
        tables: SnapshotTables | None,
    ) -> None:
        totals = self._outputs.module_totals
        writer, layouts = self._outputs.module_pairs, self._inputs.layouts
        if writer is None or layouts is None or tables is None:
            return
        residuals = self._residuals(scored)
        observations = [
            PrObservation(
                item.stored.record.repo_id,
                item.stored.record.merged_at,
                item.stored.production_paths,
                item.sar,
                residuals.get((item.stored.record.repo_id, item.stored.record.pr_id)),
            )
            for item in scored
        ]
        eligible = [
            repo
            for repo, decision in decisions.items()
            if decision.decision_of(Rq.RQ3) is Decision.ELEGIVEL and repo in languages
        ]
        rows = module_pair_records(
            observations, tables, layouts, languages, eligible, self._rules.calendar, self._logger
        )
        writer.overwrite(rows)
        self._logger.info(f"study metrics: {len(rows)} module pair rows")
        if totals is not None:
            total_rows = module_total_records(
                observations,
                tables,
                layouts,
                languages,
                list(eligible),
                self._rules.calendar,
                self._logger,
            )
            totals.overwrite(total_rows)

    def _repository_rows(
        self, stored: Sequence[StoredPullRequest], languages: dict[RepoId, Language]
    ) -> list[RepositoryReviewRecord]:
        by_repo: dict[RepoId, list[StoredPullRequest]] = defaultdict(list)
        for item in stored:
            by_repo[item.record.repo_id].append(item)
        rules = self._rules
        metadata = self._inputs.metadata()
        structures = self._inputs.structures()
        rows: list[RepositoryReviewRecord] = []
        for repo in sorted(languages, key=lambda r: r.value):
            prs = [item.pull_request for item in by_repo.get(repo, [])]
            metrics = repository_metrics(prs, rules.bots, rules.ai_agents, rules.calendar)
            info, structure = metadata.get(repo), structures.get(repo)
            rows.append(
                RepositoryReviewRecord(
                    repo_id=repo,
                    language=languages[repo],
                    human_prs=metrics.human_prs,
                    reviewed_prs=metrics.reviewed_prs,
                    dr=metrics.dr,
                    ti_hours=metrics.ti_hours,
                    ar=metrics.ar,
                    nr=metrics.nr,
                    production_loc=None if structure is None else structure.production_loc,
                    age_years=_age_years(info, rules.calendar),
                    has_ci=None if info is None else info.has_ci,
                    contributors=self._authors(prs),
                )
            )
        return rows

    def _authors(self, prs: Sequence[PullRequest]) -> int:
        """Autores humanos distintos dos PRs mesclados no período (o proxy de contribuidores)."""
        rules = self._rules
        return len(
            {
                pr.author.login.lower()
                for pr in prs
                if pr.author is not None
                and pr.merged_at is not None
                and rules.calendar.start <= pr.merged_at < rules.calendar.cutoff
                and is_human_author(pr, rules.bots, rules.ai_agents)
            }
        )

    def _module_counter(
        self, repo: RepoId, languages: Mapping[RepoId, Language]
    ) -> Callable[[StoredPullRequest], int]:
        """Nº de módulos que o PR toca, no layout congelado do snapshot final (6.3).

        O PR é gravado no funil sem layout (``touched_module_count`` = 0), então a contagem sai
        daqui, dos arquivos de produção do PR. Sem layout gravado para o repositório, vale a
        contagem gravada e o log avisa: o efeito fixo de repositório absorve a coluna constante.
        """
        source = self._inputs.layouts
        if source is not None:
            try:
                layout = source.layout_of(repo, languages[repo])
            except PermanentError as error:
                self._logger.info(f"{repo.value}: module count of PRs unavailable: {error}")
            else:
                return lambda item: len(
                    {layout.module_of(path) for path in item.production_paths} - {None}
                )
        return lambda item: item.record.touched_module_count

    def _score(
        self,
        stored: Sequence[StoredPullRequest],
        repositories: frozenset[RepoId],
        languages: Mapping[RepoId, Language],
    ) -> list[_Scored]:
        rules = self._rules
        counters: dict[RepoId, Callable[[StoredPullRequest], int]] = {}
        measured: list[tuple[StoredPullRequest, PrActivity]] = []
        for item in stored:
            pr = item.pull_request
            if item.record.repo_id not in repositories:
                continue
            if pr.merged_at is None or not rules.calendar.start <= pr.merged_at:
                continue
            if not is_human_author(pr, rules.bots, rules.ai_agents):
                continue
            activity = pr_activity(
                pr, item.production_paths, rules.bots, rules.ai_agents, rules.calendar.cutoff
            )
            if activity is not None and rules.calendar.is_observable(pr.merged_at):
                measured.append((item, activity))
        ranks = sar_ranks([activity for _, activity in measured])
        return [
            _Scored(
                item,
                activity,
                rank,
                weighted_sar(rank, rules.weights),
                weighted_sar(rank, EQUAL_SAR_WEIGHTS),
                rules.calendar.window_of(item.record.merged_at),
                counters.setdefault(
                    item.record.repo_id, self._module_counter(item.record.repo_id, languages)
                )(item),
            )
            for (item, activity), rank in zip(measured, ranks, strict=True)
        ]

    def _residuals(self, scored: Sequence[_Scored]) -> dict[tuple[RepoId, int], float]:
        """Resíduo do OLS do SAR sobre ``log1p(linhas)``, ``log1p(arquivos de produção)``, o nº de
        módulos tocados e o efeito fixo de repositório (tipo de PR só como sensibilidade).

        Repositório com um só PR na população não tem variação interna: o efeito fixo o ajustaria
        por inteiro, então ele fica sem resíduo (``NA``), e não com um zero que pareceria medida.
        """
        sizes = Counter(item.stored.record.repo_id for item in scored)
        fitted = [i for i in scored if sizes[i.stored.record.repo_id] >= _MIN_PRS_FOR_RESIDUAL]
        if not fitted:
            return {}
        if not any(i.modules for i in fitted):
            # coluna toda zero: o controle de 6.3 não existe, e o OLS não reclamaria
            self._logger.info(
                "warning: no pull request has a module count; SAR residual lacks that control"
            )
        residuals = self._regression.residuals(
            [i.sar for i in fitted],
            [
                [math.log1p(i.stored.record.changed_lines) for i in fitted],
                [math.log1p(i.activity.production_files) for i in fitted],
                [float(i.modules) for i in fitted],
            ],
            [[i.stored.record.repo_id.value for i in fitted]],
        )
        return {
            (i.stored.record.repo_id, i.stored.record.pr_id): value
            for i, value in zip(fitted, residuals, strict=True)
        }

    def _pull_request_rows(
        self, scored: Sequence[_Scored], languages: dict[RepoId, Language]
    ) -> list[PullRequestActivityRecord]:
        residuals = self._residuals(scored)
        rows = [
            PullRequestActivityRecord(
                repo_id=item.stored.record.repo_id,
                pr_id=item.stored.record.pr_id,
                language=languages[item.stored.record.repo_id],
                window=item.window,
                production_files=item.activity.production_files,
                comments_per_file=item.activity.comments_per_file,
                iteration_rate=item.activity.iteration_rate,
                coverage=item.activity.coverage,
                reviewers=item.activity.reviewers,
                valid_reviews=item.activity.valid_reviews,
                rank_comments=item.ranks.comments,
                rank_iterations=item.ranks.iterations,
                rank_coverage=item.ranks.coverage,
                rank_reviewers=item.ranks.reviewers,
                sar=item.sar,
                sar_equal=item.sar_equal,
                sar_residual=residuals.get((item.stored.record.repo_id, item.stored.record.pr_id)),
                changed_lines=item.stored.record.changed_lines,
                touched_module_count=item.modules,
            )
            for item in scored
        ]
        return sorted(rows, key=lambda r: (r.repo_id.value, r.pr_id))

    def _window_rows(
        self,
        scored: Sequence[_Scored],
        languages: dict[RepoId, Language],
        decisions: dict[RepoId, FunnelDecisionRecord],
        structures: Mapping[RepoId, StructuralMeasures],
        tables: SnapshotTables | None = None,
    ) -> list[RepositoryWindowRecord]:
        """``x_k`` por janela e, com os 14 snapshots medidos, também ``E_k`` e ``g_{k+1}``."""
        residuals = self._residuals(scored)
        by_repo: dict[RepoId, list[tuple[int, float | None, bool]]] = defaultdict(list)
        for item in scored:
            if item.window is None:
                continue
            repo = item.stored.record.repo_id
            by_repo[repo].append(
                (
                    item.window,
                    residuals.get((repo, item.stored.record.pr_id)),
                    item.activity.reviewed,
                )
            )
        rules = self._rules
        rows: list[RepositoryWindowRecord] = []
        for repo in sorted(by_repo, key=lambda r: r.value):
            eligible = decisions[repo].decision_of(Rq.RQ4) is Decision.ELEGIVEL
            edges, growth, edges_start = self._structure_of(structures.get(repo), tables, repo)
            rows.extend(
                RepositoryWindowRecord(
                    repo,
                    languages[repo],
                    e.window,
                    e.prs,
                    e.reviewed_prs,
                    e.x,
                    eligible,
                    edges.get(e.window),
                    growth.get(e.window),
                    edges_start,
                )
                for e in window_exposures(by_repo[repo], rules.n_min, rules.calendar)
            )
        return rows

    def _structure_of(
        self, measures: StructuralMeasures | None, tables: SnapshotTables | None, repo: RepoId
    ) -> tuple[dict[int, int | None], dict[int, float | None], int | None]:
        """``E_k`` (de 1 a 13), ``g_{k+1}`` (de 1 a 12) e ``E_0``.

        Valem as arestas dos snapshots gravados, com a cobertura de parse de cada um; sem elas, a
        evidência dos 14 snapshots do funil (só existe para quem chegou ao A2).
        """
        calendar = self._rules.calendar
        snaps = None if tables is None else tables.of(repo)
        if snaps is not None:
            series = snaps.edges_between(calendar)
            return series, growth_by_window(series, calendar), snaps.edges_at_start()
        if measures is None or measures.pairs is None:
            return {}, {}, None
        edges = {k: measures.pairs.edges_by_snapshot[k] for k in range(1, calendar.count + 1)}
        return edges, growth_by_window(edges, calendar), measures.pairs.edges_by_snapshot[0]

    def _reliability(
        self, scored: Sequence[_Scored], decisions: dict[RepoId, FunnelDecisionRecord]
    ) -> ReliabilityRecord:
        """ICC(1) do SAR dentro de repositório por janela, centrado por repositório (7.2).

        Só entram os repositórios elegíveis à RQ4 e as unidades com ao menos ``n_min`` PRs
        revisados, as mesmas que dão ``x_k`` válido.
        """
        eligible = [
            (i, (i.stored.record.repo_id, i.window))
            for i in scored
            if i.window is not None
            and decisions[i.stored.record.repo_id].decision_of(Rq.RQ4) is Decision.ELEGIVEL
        ]
        reviewed = Counter(unit for i, unit in eligible if i.activity.reviewed)
        valid = [(i, unit) for i, unit in eligible if reviewed[unit] >= self._rules.n_min]
        centered = center_by_repository(
            [i.sar for i, _ in valid], [i.stored.record.repo_id for i, _ in valid]
        )
        result = reliability(centered, [unit for _, unit in valid])
        verdict = result.verdict
        return ReliabilityRecord(
            _RQ4_SCOPE,
            result.units,
            result.observations,
            result.icc,
            result.median_size,
            result.reliability,
            None if verdict is None else verdict.value,
        )


def _structural_repositories(decisions: dict[RepoId, FunnelDecisionRecord]) -> frozenset[RepoId]:
    """Elegíveis a RQ2, RQ3 ou RQ4: a população de ajuste dos ranks (6.3)."""
    wanted = (Rq.RQ2, Rq.RQ3, Rq.RQ4)
    return frozenset(
        repo
        for repo, decision in decisions.items()
        if any(decision.decision_of(rq) is Decision.ELEGIVEL for rq in wanted)
    )


_DAYS_PER_YEAR = 365.25


def _age_years(info: RepositoryMetadata | None, calendar: StudyCalendar) -> float | None:
    """Idade do repositório em anos no corte (2026-10-24); vazia sem a data de criação."""
    if info is None or info.created_at is None:
        return None
    return max(0.0, (calendar.cutoff - info.created_at).days / _DAYS_PER_YEAR)
