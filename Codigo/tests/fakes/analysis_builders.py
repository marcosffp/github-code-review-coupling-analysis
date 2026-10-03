"""Fábricas de registros de métricas e de ``AnalysisInput`` para os testes de análise."""

from dataclasses import replace
from typing import Any

from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from tests.fakes.contract_builders import repo

__all__ = ["pr_metrics", "release_metrics_record"]


def pr_metrics(
    pr_id: int = 1, full_name: str = "o/r", sar: float = 0.5, **overrides: Any
) -> PullRequestMetricsRecord:
    default = PullRequestMetricsRecord(
        repo_id=repo(full_name),
        pr_id=pr_id,
        review_density=1.0,
        iteration_rate=1.0,
        relative_coverage=0.5,
        review_activity_score=sar,
        changed_lines=10,
        modules_ratio=0.5,
        pr_type=PullRequestType.FEAT,
    )
    return replace(default, **overrides)


def release_metrics_record(
    position: int = 0,
    full_name: str = "o/r",
    asi: float | None = 0.5,
    delta_i_release: float | None = None,
    mean_sar_period: float | None = None,
) -> ReleaseMetricsRecord:
    return ReleaseMetricsRecord(
        repo_id=repo(full_name),
        release_index=ReleaseIndex(position),
        asi=asi,
        delta_i_release=delta_i_release,
        mean_sar_period=mean_sar_period,
    )
