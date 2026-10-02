"""Comando ``validate``: valida o contrato de dados do integrante."""

from collections.abc import Sequence
from typing import Final

from revarq.application.stage_options import StageOptions
from revarq.application.stages.validate_data import ValidateData
from revarq.application.unit_of_work import RunSummary
from revarq.cli.common import Stage, note_ignored_options, run_stage
from revarq.factories.container import Container

__all__ = ["main"]

_STAGE: Final = "validate"


class _ValidationStage:
    """Mostra o resultado como resumo: cada violação do relatório conta como uma falha."""

    def __init__(self, stage: ValidateData) -> None:
        self._stage = stage

    def run(self, options: StageOptions) -> RunSummary:
        note_ignored_options(options)
        report = self._stage.run()
        if report.passed:
            return RunSummary((_STAGE,), (), ())
        return RunSummary((), (), tuple(report.render().splitlines()))


def main(argv: Sequence[str] | None = None) -> int:
    """Devolve 1 se o relatório reprovar."""

    def pick(container: Container) -> Stage:
        return _ValidationStage(container.validate_data())

    return run_stage(argv, "validate the data contract of the member", pick, _STAGE)
