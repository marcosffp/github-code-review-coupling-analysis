"""Comando ``extract-pr-edges``: layered coupling responses per pull request."""

from collections.abc import Sequence

from revarq.application.stages.extract_pr_edges import STAGE
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "compute the layered coupling responses of each pull request (diff-local extraction)",
        lambda container: container.extract_pr_edges(),
        STAGE,
    )
