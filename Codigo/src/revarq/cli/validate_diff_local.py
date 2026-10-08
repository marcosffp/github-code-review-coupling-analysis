"""Comando ``validate-diff-local``: gate of the diff-local extraction against the full one."""

from collections.abc import Sequence

from revarq.application.stages.validate_diff_local import STAGE
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "measure the agreement between the diff-local and the full edge extraction (G2, G5, G6)",
        lambda container: container.validate_diff_local(),
        STAGE,
    )
