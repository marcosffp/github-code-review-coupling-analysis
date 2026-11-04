"""Comando ``compute-study-metrics``: as métricas v1.3 sobre os PRs do funil."""

from collections.abc import Sequence
from typing import Final

from revarq.cli.common import run_stage, single_step

__all__ = ["main"]

_STAGE: Final = "compute-study-metrics"


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "compute DR, TI, AR, NR, the weighted SAR and the window exposure (v1.3, 6.3 and 7.2)",
        lambda container: single_step(_STAGE, container.compute_study_metrics().run),
        _STAGE,
    )
