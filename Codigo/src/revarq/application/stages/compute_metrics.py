"""Etapa 10: calcula as métricas de PR e de release sobre os consolidados."""

from dataclasses import dataclass

from revarq.application.pull_request_metrics import pull_request_metrics
from revarq.application.release_metrics import release_metrics
from revarq.domain.errors import ContractViolation
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["ComputeMetrics", "MetricsInputs", "MetricsOutputs"]

_CONSOLIDATE_FIRST = "run revarq-consolidate first; run revarq-validate"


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


class ComputeMetrics:
    """Lê os consolidados e grava ``metricas_pr.csv`` e ``metricas_release.csv``.

    Consolidado de PRs ou de releases vazio (ou ausente) é ``ContractViolation``.
    """

    def __init__(self, inputs: MetricsInputs, outputs: MetricsOutputs) -> None:
        self._inputs = inputs
        self._outputs = outputs

    def run(self) -> None:
        """Calcula as duas tabelas e as grava por inteiro (``overwrite``)."""
        prs = self._inputs.pull_requests.read_all()
        releases = self._inputs.releases.read_all()
        if not prs or not releases:
            raise ContractViolation(_CONSOLIDATE_FIRST)
        pr_metrics = pull_request_metrics(prs, self._inputs.deltas.read_all())
        couplings = self._inputs.couplings.read_all()
        release_records = release_metrics(couplings, pr_metrics, prs, releases)
        self._outputs.pull_request_metrics.overwrite(pr_metrics)
        self._outputs.release_metrics.overwrite(release_records)
