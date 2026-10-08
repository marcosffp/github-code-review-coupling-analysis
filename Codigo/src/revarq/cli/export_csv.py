"""Comando ``export-csv``: exporta os dados coletados como arquivos CSV."""

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from revarq.application.stage_options import StageOptions
from revarq.application.stages.export_csv import ExportCsv
from revarq.application.unit_of_work import RunSummary
from revarq.cli.common import DEFAULT_CONFIG, CliArgs, Stage, run_parsed
from revarq.factories.container import Container

__all__ = ["main"]

_STAGE: Final = "export-csv"
_DESCRIPTION: Final = (
    "export the collected data as CSV files in <data_dir>/exportacao, whichever storage "
    "adapter is configured"
)


class _ExportStage:
    """Adapta ``ExportCsv`` à ``Stage``: mostra o aviso e aplica o filtro de esquemas."""

    def __init__(self, stage: ExportCsv, schemas: frozenset[str]) -> None:
        self._stage = stage
        self._schemas = schemas

    def run(self, options: StageOptions) -> RunSummary:
        if self._stage.notice:
            print(self._stage.notice)
        return self._stage.run(self._schemas)


def _parse(argv: Sequence[str] | None) -> tuple[CliArgs, frozenset[str]]:
    """``--only`` aqui é o nome de um esquema (por exemplo ``reviews``), não um repositório."""
    parser = argparse.ArgumentParser(description=_DESCRIPTION)
    parser.add_argument("--config", type=Path, default=Path(DEFAULT_CONFIG), help="arquivo TOML")
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="SCHEMA",
        help="exporta só este esquema, por exemplo reviews (pode repetir)",
    )
    parsed = parser.parse_args(argv)
    return CliArgs(parsed.config, StageOptions()), frozenset(parsed.only)


def main(argv: Sequence[str] | None = None) -> int:
    """Devolve 0 sem falhas, 1 se algum arquivo falhou e 2 para esquema ou config inválidos."""
    args, schemas = _parse(argv)

    def pick(container: Container) -> Stage:
        return _ExportStage(container.export_csv(), schemas)

    return run_parsed(args, pick, _STAGE)
