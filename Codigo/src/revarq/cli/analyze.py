"""Comando ``analyze``: responde às RQ1 a RQ4 com tabelas e gráficos."""

from collections.abc import Sequence
from typing import Final

from revarq.cli.common import run_stage, single_step

__all__ = ["main"]

_STAGE: Final = "analyze"


def main(argv: Sequence[str] | None = None) -> int:
    return run_stage(
        argv,
        "analyze the consolidated metrics and write the RQ1-RQ4 tables and charts",
        lambda container: single_step(_STAGE, container.analyze().run),
        _STAGE,
    )
