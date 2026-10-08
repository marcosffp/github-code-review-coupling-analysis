"""Comando ``extract-snapshot-edges``: extract the file graph of each snapshot with its modules."""

from collections.abc import Sequence

from revarq.application.stages.extract_snapshot_edges import STAGE
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "extract the file graph of each snapshot with the module of each end",
        lambda container: container.extract_snapshot_edges(),
        STAGE,
    )
