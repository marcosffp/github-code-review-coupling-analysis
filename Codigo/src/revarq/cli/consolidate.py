"""Comando ``consolidate``: junta os arquivos dos seis integrantes."""

from collections.abc import Sequence
from typing import Final

from revarq.cli.common import run_stage, single_step

__all__ = ["main"]

_STAGE: Final = "consolidate"


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "consolidate the files of the six members",
        lambda container: single_step(_STAGE, container.consolidate().run),
        _STAGE,
    )
