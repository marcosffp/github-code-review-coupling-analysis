"""Comando ``compute-delta``: compute the instability delta of each sampled pull request."""

from collections.abc import Sequence

from revarq.application.stages.compute_delta import ComputeDelta
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "compute the instability delta of each sampled pull request",
        lambda container: container.compute_delta(),
        ComputeDelta.STAGE,
    )
