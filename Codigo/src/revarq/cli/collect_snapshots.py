"""Comando ``collect-snapshots``: collect one code snapshot per fixed window."""

from collections.abc import Sequence

from revarq.application.stages.collect_snapshots import STAGE
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "collect the default-branch commit at the end of each fixed window",
        lambda container: container.collect_snapshots(),
        STAGE,
        exclusive=True,
    )
