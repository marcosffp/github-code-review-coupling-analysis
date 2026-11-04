"""Comando ``select-repos``: select and draw the repositories."""

from collections.abc import Sequence

from revarq.application.stages.select_repositories import EvaluateCandidates
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "select and draw the repositories",
        lambda container: container.select_repositories(),
        EvaluateCandidates.STAGE,
        exclusive=True,
    )
