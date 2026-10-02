"""Comando ``check-repo``: check the modules and the extractor of each starter."""

from collections.abc import Sequence

from revarq.application.stages.check_repository import STAGE
from revarq.cli.common import run_stage

__all__ = ["main"]


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "check the modules and the extractor of each starter",
        lambda container: container.check_repository(),
        STAGE,
    )
