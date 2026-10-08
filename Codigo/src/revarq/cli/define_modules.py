"""Comando ``define-modules``: freeze the module layout at the last snapshot of each repository."""

from collections.abc import Sequence

from revarq.application.stages.define_modules import STAGE
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "freeze the module layout at the last snapshot of each repository",
        lambda container: container.define_modules(),
        STAGE,
    )
