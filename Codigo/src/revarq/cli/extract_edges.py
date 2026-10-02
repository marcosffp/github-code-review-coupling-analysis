"""Comando ``extract-edges``: extract the dependency edges of each commit."""

from collections.abc import Sequence

from revarq.application.stages.extract_edges import ExtractEdges
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "extract the dependency edges of each commit",
        lambda container: container.extract_edges(),
        ExtractEdges.STAGE,
    )
