"""Medidas de estrutura de módulos e de extratibilidade de um candidato (protocolo 5.5 e 5.6)."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_finite, require_non_blank, require_non_negative
from revarq.domain.models.language import Language

__all__ = ["StructureAssessment", "StructureMeasures"]

_COUNT_FIELDS = (
    "module_count",
    "production_files",
    "largest_module_files",
    "measured_edges",
    "cross_edges",
    "retained_modules",
    "files_with_internal_import",
    "files_with_out_edge",
    "unresolved_imports",
    "diff_checked",
    "diff_matches",
    "unparsed_files",
)


@dataclass(frozen=True, slots=True)
class StructureMeasures:
    """Contagens brutas do piloto de um candidato; as razões são derivadas delas.

    Do último snapshot: ``module_count`` módulos do layout congelado, ``production_files``
    arquivos de produção que têm módulo, ``largest_module_files`` os do maior módulo,
    ``measured_edges`` arestas entre arquivos de produção com módulo e ``cross_edges`` as que
    cruzam a fronteira de módulo. ``retained_modules`` são os módulos do último snapshot que já
    têm arquivos no primeiro. ``files_with_internal_import`` são os arquivos com módulo que têm
    aresta de saída ou import interno não resolvido (``workspace``) e ``files_with_out_edge`` os
    que têm ao menos uma aresta de saída (Python). ``unresolved_imports`` soma ``workspace`` e
    ``alias`` (TypeScript). ``extraction_seconds`` é o maior tempo de extração por commit.
    ``modules_with_cross_edge`` são os módulos com ao menos uma aresta entre módulos, ou seja, os
    que têm a instabilidade ``I`` definida (``Ca + Ce > 0``); ``None`` se não foi calculado.
    ``unparsed_files`` são os arquivos de produção que o extrator não leu por erro de sintaxe.
    ``production_loc`` são as linhas físicas dos arquivos de produção com módulo (RQ1: tamanho do
    repositório); ``None`` se algum arquivo não pôde ser lido.
    ``diff_checked`` PRs do piloto tiveram ``git diff --name-only`` comparado com a lista de
    arquivos do PR, e ``diff_matches`` coincidiram.
    """

    language: Language
    module_count: int
    production_files: int
    largest_module_files: int
    measured_edges: int
    cross_edges: int
    retained_modules: int
    files_with_internal_import: int
    files_with_out_edge: int
    unresolved_imports: int
    extraction_seconds: float
    diff_checked: int
    diff_matches: int
    unparsed_files: int = 0
    modules_with_cross_edge: int | None = None
    production_loc: int | None = None

    def __post_init__(self) -> None:
        for name in _COUNT_FIELDS:
            require_non_negative(getattr(self, name), name)
        if self.production_loc is not None:
            require_non_negative(self.production_loc, "production_loc")
        require_finite(self.extraction_seconds, "extraction_seconds")
        require_non_negative(self.extraction_seconds, "extraction_seconds")
        self._require_consistent()

    def _require_consistent(self) -> None:
        pairs = (
            ("largest_module_files", self.largest_module_files, self.production_files),
            ("cross_edges", self.cross_edges, self.measured_edges),
            ("retained_modules", self.retained_modules, self.module_count),
            ("files_with_out_edge", self.files_with_out_edge, self.files_with_internal_import),
            ("diff_matches", self.diff_matches, self.diff_checked),
        )
        for name, part, whole in pairs:
            if part > whole:
                raise ContractViolation(f"{name}={part} exceeds its total {whole}")

    @property
    def largest_module_share(self) -> float:
        """Fração dos arquivos de produção com módulo que pertence ao maior módulo."""
        return _ratio(self.largest_module_files, self.production_files, empty=0.0)

    @property
    def cross_edge_share(self) -> float:
        """Fração das arestas medidas que cruza a fronteira de módulo (0 sem arestas)."""
        return _ratio(self.cross_edges, self.measured_edges, empty=0.0)

    @property
    def retained_share(self) -> float:
        """Fração dos módulos do último snapshot que já tinha arquivos no primeiro."""
        return _ratio(self.retained_modules, self.module_count, empty=0.0)

    @property
    def edge_coverage(self) -> float:
        """Arquivos com import interno que têm aresta de saída; 1 quando não há import interno."""
        return _ratio(self.files_with_out_edge, self.files_with_internal_import, empty=1.0)

    @property
    def unresolved_ratio(self) -> float | None:
        """Não resolvidos sobre arestas medidas; ``None`` com não resolvidos e nenhuma aresta."""
        if self.measured_edges == 0:
            return 0.0 if self.unresolved_imports == 0 else None
        return self.unresolved_imports / self.measured_edges

    @property
    def diff_agreement(self) -> float:
        """Fração dos PRs do piloto em que o ``git diff`` coincide com a lista (0 sem PRs)."""
        return _ratio(self.diff_matches, self.diff_checked, empty=0.0)


@dataclass(frozen=True, slots=True)
class StructureAssessment:
    """Resultado da avaliação estrutural: as medidas, ou o motivo de não ter sido possível medir.

    Exatamente um dos dois existe. ``failure`` descreve a falha de clone, de layout ou de
    extração (``PermanentError``), que reprova o candidato.
    """

    measures: StructureMeasures | None
    failure: str | None = None

    def __post_init__(self) -> None:
        if (self.measures is None) == (self.failure is None):
            raise ContractViolation("an assessment has either measures or a failure, not both")
        if self.failure is not None:
            require_non_blank(self.failure, "failure")


def _ratio(part: int, whole: int, *, empty: float) -> float:
    return empty if whole == 0 else part / whole
