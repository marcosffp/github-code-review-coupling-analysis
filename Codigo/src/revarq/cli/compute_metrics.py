"""Comando ``compute-metrics``: calcula as métricas dos PRs e das releases."""

from collections.abc import Sequence
from typing import Final

from revarq.cli.common import run_stage, single_step

__all__ = ["main"]

_STAGE: Final = "compute-metrics"


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "compute the pull request and release metrics from the consolidated files",
        lambda container: single_step(_STAGE, container.compute_metrics().run),
        _STAGE,
    )
