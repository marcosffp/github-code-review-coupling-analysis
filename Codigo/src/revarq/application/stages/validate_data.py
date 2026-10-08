"""Etapa 8: valida os arquivos de dados de um integrante (seção 3.9)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from revarq.application.collection_quality import check_collection_quality
from revarq.application.extractability_report import render_extractability
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.extractability import extractability_rows
from revarq.domain.validation.validation_report import ValidationReport, validate
from revarq.domain.validation.validation_rule import ValidationRule
from revarq.domain.validation.violation import Violation
from revarq.ports.collection_qc_store import CollectionQcStore
from revarq.ports.contract_source import ContractSource

__all__ = ["ExtractabilityOutput", "ValidateData"]


@dataclass(frozen=True, slots=True)
class ExtractabilityOutput:
    """Para onde vai ``logs/extratibilidade_Pn.csv`` e o corte que ele mostra."""

    writer: Callable[[str], None]
    maximum: float


class ValidateData:
    """Junta as violações da leitura com as das regras e grava o relatório.

    A etapa é do integrante ``member``. O CLI devolve código 1 se o relatório reprovar.

    Com ``quality``, confere também o controle de qualidade da coleta (protocolo 7.12): relê a
    contagem de PRs do armazenamento, regrava as linhas de ``logs/qc_coleta_Pn.csv`` com ela e
    reprova, citando o repositório, quando o armazenamento não bate com a soma das buscas, há
    busca no teto de 1000 ou PR truncado.

    Com ``extractability``, grava a razão de não resolvidos por repositório (protocolo 5.6, L13)
    em ``logs/extratibilidade_Pn.csv`` quando há dados de snapshot; a regra
    ``unresolved_ratio_within_limit`` é quem reprova.
    """

    def __init__(  # noqa: PLR0913 - uma dependência por porta usada pela etapa
        self,
        source: ContractSource,
        rules: Sequence[ValidationRule],
        report_writer: Callable[[str], None],
        justifications: Callable[[], frozenset[RepoId]],
        member: Member,
        *,
        quality: CollectionQcStore | None = None,
        extractability: ExtractabilityOutput | None = None,
    ) -> None:
        self._source = source
        self._rules = tuple(rules)
        self._report_writer = report_writer
        self._justifications = justifications
        self._member = member
        self._quality = quality
        self._extractability = extractability

    def run(self) -> ValidationReport:
        """Valida o contrato do integrante e grava o texto do relatório."""
        loaded = self._source.load(self._member, self._justifications())
        rule_report = validate(loaded.dataset, self._rules)
        quality = self._check_quality(loaded.dataset)
        self._write_extractability(loaded.dataset)
        report = ValidationReport((*loaded.violations, *rule_report.violations, *quality))
        self._report_writer(report.render())
        return report

    def _write_extractability(self, data: ContractDataset) -> None:
        if self._extractability is None:
            return
        rows = extractability_rows(data)
        if rows:
            self._extractability.writer(render_extractability(rows, self._extractability.maximum))

    def _check_quality(self, data: ContractDataset) -> tuple[Violation, ...]:
        if self._quality is None:
            return ()
        verdict = check_collection_quality(data, self._quality.read_all())
        for record in verdict.records:
            self._quality.save(record)
        return verdict.violations
