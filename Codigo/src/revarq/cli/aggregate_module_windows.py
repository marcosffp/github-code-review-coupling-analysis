"""Comando ``aggregate-module-windows``: boundary edge counts per module and window."""

from collections.abc import Sequence

from revarq.application.stages.aggregate_module_windows import STAGE
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "count the boundary edges of each module in each window and their growth",
        lambda container: container.aggregate_module_windows(),
        STAGE,
    )
