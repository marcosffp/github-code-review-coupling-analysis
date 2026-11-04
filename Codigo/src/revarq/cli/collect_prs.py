"""Comando ``collect-prs``: sample and collect the pull requests of each starter."""

from collections.abc import Sequence

from revarq.application.stages.collect_pull_requests import CollectPullRequests
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "sample and collect the pull requests of each starter",
        lambda container: container.collect_pull_requests(),
        CollectPullRequests.STAGE,
        exclusive=True,
    )
