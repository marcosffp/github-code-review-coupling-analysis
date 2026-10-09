"""Fábricas das medidas e das avaliações estruturais de um candidato."""

from dataclasses import replace
from typing import Any

from revarq.domain.models.language import Language
from revarq.domain.models.structure_measures import StructureAssessment, StructureMeasures

__all__ = ["FakeStructure", "structure_measures"]


def structure_measures(language: Language = Language.PYTHON, **overrides: Any) -> StructureMeasures:
    """Medidas que passam em todos os limites padrão; cada teste muda o que quer provar."""
    default = StructureMeasures(
        language=language,
        module_count=10,
        production_files=100,
        largest_module_files=30,
        measured_edges=50,
        cross_edges=25,
        retained_modules=9,
        files_with_internal_import=40,
        files_with_out_edge=40,
        unresolved_imports=5,
        extraction_seconds=10.0,
        diff_checked=20,
        diff_matches=20,
    )
    return replace(default, **overrides)


class FakeStructure:
    """Evidência estrutural com a avaliação pronta."""

    def __init__(self, assessment: StructureAssessment) -> None:
        self._assessment = assessment
        self.calls = 0

    def structure(self) -> StructureAssessment:
        self.calls += 1
        return self._assessment
