"""Etapa 10: calcula as métricas de PR e de release sobre os consolidados."""

from dataclasses import dataclass

from revarq.application.module_window_metrics import module_window_metrics
from revarq.application.pull_request_metrics import pull_request_metrics
from revarq.application.pull_request_sar_metrics import pull_request_sar_metrics
from revarq.application.release_metrics import release_metrics
from revarq.application.residual_sar import with_residual_sar
from revarq.application.sar_metrics_checks import (
    check_module_window_rows,
    check_pull_request_rows,
)
from revarq.domain.errors import ContractViolation
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.language import Language
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.review_record import ReviewRecord
from revarq.ports.regression_residuals import RegressionResiduals
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = [
    "ComputeMetrics",
    "MetricsInputs",
    "MetricsOutputs",
    "SarMetricsInputs",
    "SarMetricsOutputs",
    "SarMetricsSetup",
]

_CONSOLIDATE_FIRST = "run revarq-consolidate first; run revarq-validate"
_SKIPPED = "warning: {table} skipped: {reason}"


@dataclass(frozen=True, slots=True)
class MetricsInputs:
    """Leitores dos arquivos consolidados."""

    pull_requests: RecordReader[PullRequestRecord]
    deltas: RecordReader[DeltaRecord]
    couplings: RecordReader[CouplingRecord]
    releases: RecordReader[ReleaseRecord]


@dataclass(frozen=True, slots=True)
class MetricsOutputs:
    """Escritores de ``metricas_pr.csv`` e ``metricas_release.csv``."""

    pull_request_metrics: RecordWriter[PullRequestMetricsRecord]
    release_metrics: RecordWriter[ReleaseMetricsRecord]


@dataclass(frozen=True, slots=True)
class SarMetricsInputs:
    """Leitores dos consolidados extras das tabelas novas (SAR por ranks)."""

    repositories: RecordReader[RepositoryRecord]
    reviews: RecordReader[ReviewRecord]
    inline_comments: RecordReader[InlineCommentRecord]
    conversation_comments: RecordReader[ConversationCommentRecord]
    pr_edges: RecordReader[PullRequestEdgeRecord]
    module_windows: RecordReader[ModuleWindowRecord]


@dataclass(frozen=True, slots=True)
class SarMetricsOutputs:
    """Escritores de ``metricas_pr_sar`` e ``metricas_modulo_janela``."""

    pull_request_sar: RecordWriter[PullRequestSarRecord]
    module_window_sar: RecordWriter[ModuleWindowSarRecord]


@dataclass(frozen=True, slots=True)
class SarMetricsSetup:
    """Tudo o que a parte nova da etapa precisa; sem ela (ou sem ``[study]``) ela é pulada."""

    inputs: SarMetricsInputs
    outputs: SarMetricsOutputs
    regression: RegressionResiduals
    logger: RunLogger


class ComputeMetrics:
    """Lê os consolidados e grava as métricas legadas e, se possível, as tabelas novas.

    Consolidado de PRs ou de releases vazio (ou ausente) é ``ContractViolation``. As saídas
    legadas (``metricas_pr`` e ``metricas_release``) não dependem das novas. A parte nova
    (``metricas_pr_sar`` e ``metricas_modulo_janela``) só roda com ``sar`` configurado, isto é,
    com ``[study]`` completo; sem os dados que ela exige, cada tabela é pulada com um aviso.
    """

    def __init__(
        self,
        inputs: MetricsInputs,
        outputs: MetricsOutputs,
        sar: SarMetricsSetup | None = None,
    ) -> None:
        self._inputs = inputs
        self._outputs = outputs
        self._sar = sar

    def run(self) -> None:
        """Calcula as tabelas e as grava por inteiro (``overwrite``)."""
        prs = self._inputs.pull_requests.read_all()
        releases = self._inputs.releases.read_all()
        if not prs or not releases:
            raise ContractViolation(_CONSOLIDATE_FIRST)
        pr_metrics = pull_request_metrics(prs, self._inputs.deltas.read_all())
        couplings = self._inputs.couplings.read_all()
        release_records = release_metrics(couplings, pr_metrics, prs, releases)
        self._outputs.pull_request_metrics.overwrite(pr_metrics)
        self._outputs.release_metrics.overwrite(release_records)
        if self._sar is not None:
            _SarRun(self._sar, prs).run()


class _SarRun:
    """Calcula e grava as duas tabelas novas a partir dos PRs já lidos."""

    def __init__(self, setup: SarMetricsSetup, prs: list[PullRequestRecord]) -> None:
        self._setup = setup
        self._prs = prs

    def run(self) -> None:
        sar_rows = self._pull_request_rows()
        if sar_rows:
            self._module_window_rows(sar_rows)

    def _skip(self, table: str, reason: str) -> None:
        self._setup.logger.info(_SKIPPED.format(table=table, reason=reason))

    def _languages(self) -> dict[RepoId, Language]:
        """Linguagem dos titulares: só eles entram nas análises, como em ``AnalysisLoader``."""
        records = self._setup.inputs.repositories.read_all()
        return {r.repo_id: r.language for r in records if r.status is RepositoryStatus.STARTER}

    def _pull_request_rows(self) -> tuple[PullRequestSarRecord, ...]:
        inputs = self._setup.inputs
        languages = self._languages()
        starters = [pr for pr in self._prs if pr.repo_id in languages]
        rows = pull_request_sar_metrics(
            starters,
            inputs.reviews.read_all(),
            inputs.inline_comments.read_all(),
            inputs.conversation_comments.read_all(),
            languages,
        )
        if not rows:
            self._skip("metricas_pr_sar", "no pull request has a fixed window yet")
            return ()
        check_pull_request_rows(rows, starters)
        with_residual = with_residual_sar(rows, self._setup.regression)
        self._setup.outputs.pull_request_sar.overwrite(with_residual)
        return with_residual

    def _module_window_rows(self, sar_rows: tuple[PullRequestSarRecord, ...]) -> None:
        inputs = self._setup.inputs
        windows = inputs.module_windows.read_all()
        edges = inputs.pr_edges.read_all()
        if not windows or not edges:
            self._skip("metricas_modulo_janela", "pr_arestas or modulo_janela is empty")
            return
        languages = self._languages()
        known = [w for w in windows if w.repo_id in languages]
        rows = module_window_metrics(sar_rows, edges, known, languages)
        check_module_window_rows(rows, known)
        self._setup.outputs.module_window_sar.overwrite(rows)
