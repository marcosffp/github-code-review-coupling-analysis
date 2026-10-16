"""Comando ``check-prefix``: confere se as máquinas cobrem o prefixo global dos aprovados."""

from collections.abc import Sequence
from typing import Final

from revarq.cli.common import run_stage, single_step

__all__ = ["main"]

_STAGE: Final = "check-prefix"


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "check that every member covers the global prefix of approved repositories",
        lambda container: single_step(_STAGE, container.check_prefix().run),
        _STAGE,
    )
