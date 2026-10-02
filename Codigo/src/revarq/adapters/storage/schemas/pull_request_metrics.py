"""Schema de ``metricas_pr.csv`` (seção 3.8)."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, REPO_ID
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_type import PullRequestType

__all__ = ["PULL_REQUEST_METRICS_SCHEMA"]

PULL_REQUEST_METRICS_SCHEMA: Final = Schema(
    name="metricas_pr",
    folder="metricas",
    record_type=PullRequestMetricsRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("dr", "review_density", RATIO),
        Column("ti", "iteration_rate", RATIO),
        Column("ar", "relative_coverage", RATIO),
        Column("sar", "review_activity_score", RATIO),
        Column("delta_i", "delta_i", RATIO, optional=True),
        Column("delta_relativo", "delta_relative", RATIO, optional=True),
        Column("linhas_alteradas", "changed_lines", INTEGER),
        Column("modulos_prop", "modules_ratio", RATIO),
        Column("tipo_pr", "pr_type", EnumCodec(PullRequestType)),
    ),
    key=("repo_id", "pr_id"),
)
