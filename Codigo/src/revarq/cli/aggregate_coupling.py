"""Comando ``aggregate-coupling``: aggregate the coupling of each release."""

from collections.abc import Sequence

from revarq.application.stages.aggregate_coupling import AggregateCoupling
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "aggregate the coupling of each release",
        lambda container: container.aggregate_coupling(),
        AggregateCoupling.STAGE,
    )
