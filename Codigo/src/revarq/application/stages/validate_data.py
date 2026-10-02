"""Etapa 8: valida os arquivos de dados de um integrante (seção 3.9)."""

from collections.abc import Callable, Sequence

from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.validation_report import ValidationReport, validate
from revarq.domain.validation.validation_rule import ValidationRule
from revarq.ports.contract_source import ContractSource

__all__ = ["ValidateData"]


class ValidateData:
    """Junta as violações da leitura com as das regras e grava o relatório.

    A etapa é do integrante ``member``. O CLI devolve código 1 se o relatório reprovar.
    """

    def __init__(
        self,
        source: ContractSource,
        rules: Sequence[ValidationRule],
        report_writer: Callable[[str], None],
        justifications: Callable[[], frozenset[RepoId]],
        member: Member,
    ) -> None:
        self._source = source
        self._rules = tuple(rules)
        self._report_writer = report_writer
        self._justifications = justifications
        self._member = member

    def run(self) -> ValidationReport:
        """Valida o contrato do integrante e grava o texto do relatório."""
        loaded = self._source.load(self._member, self._justifications())
        rule_report = validate(loaded.dataset, self._rules)
        report = ValidationReport((*loaded.violations, *rule_report.violations))
        self._report_writer(report.render())
        return report
