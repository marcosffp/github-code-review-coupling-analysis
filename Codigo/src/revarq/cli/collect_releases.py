"""Comando ``collect-releases``: collect the stable releases of each repository."""

from collections.abc import Sequence

from revarq.application.stages.collect_releases import STAGE
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "collect the stable releases of each repository",
        lambda container: container.collect_releases(),
        STAGE,
    )
