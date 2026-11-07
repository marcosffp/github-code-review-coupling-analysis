"""Comando ``paper``: compila o artigo em ``Artefatos/artigo`` (ver ``scripts/build_paper.py``)."""

import runpy
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

__all__ = ["main"]

# src/revarq/cli/paper.py -> Codigo/
_SCRIPT: Final = Path(__file__).resolve().parents[3] / "scripts" / "build_paper.py"


def main(argv: Sequence[str] | None = None) -> int:
    """Executa ``scripts/build_paper.py``; o código fica no script para ser lido sem o pacote."""
    if not _SCRIPT.is_file():
        sys.exit(f"{_SCRIPT} não encontrado (o comando `paper` exige o checkout do repositório).")
    module = runpy.run_path(str(_SCRIPT), run_name="build_paper")
    result: int = module["main"](list(argv) if argv is not None else None)
    return result
