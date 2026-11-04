"""Comando ``check-prefix``: confere se as máquinas cobrem o prefixo global dos aprovados."""

from collections.abc import Sequence
from typing import Final

from revarq.cli.common import run_stage, single_step
from revarq.factories.container import Container

__all__ = ["main"]

_STAGE: Final = "check-prefix"


def _check(container: Container) -> None:
    container.check_prefix().run()


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "check that every member covers the global prefix of approved repositories",
        lambda container: single_step(_STAGE, lambda: _check(container)),
        _STAGE,
    )
