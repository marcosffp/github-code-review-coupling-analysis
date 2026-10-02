"""Schema de ``metricas_release.csv`` (seção 3.8)."""

from typing import Final

from revarq.adapters.storage.codecs.shared import RATIO, RELEASE_INDEX, REPO_ID
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord

__all__ = ["RELEASE_METRICS_SCHEMA"]

RELEASE_METRICS_SCHEMA: Final = Schema(
    name="metricas_release",
    folder="metricas",
    record_type=ReleaseMetricsRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("release_idx", "release_index", RELEASE_INDEX),
        Column("asi", "asi", RATIO, optional=True),
        Column("delta_i_release", "delta_i_release", RATIO, optional=True),
        Column("sar_medio_periodo", "mean_sar_period", RATIO, optional=True),
    ),
    key=("repo_id", "release_idx"),
)
