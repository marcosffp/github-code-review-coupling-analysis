"""Escopos de análise: o geral e um por linguagem."""

from dataclasses import dataclass

from revarq.application.analysis.analysis_input import AnalysisInput
from revarq.domain.models.language import Language

__all__ = ["GENERAL_LABEL", "Scope", "scopes_of"]

GENERAL_LABEL = "geral"


@dataclass(frozen=True, slots=True)
class Scope:
    label: str
    language: Language | None


def scopes_of(data: AnalysisInput) -> tuple[Scope, ...]:
    """O escopo geral seguido de um escopo por linguagem, em ordem alfabética."""
    general = Scope(GENERAL_LABEL, None)
    return (general, *(Scope(language.value, language) for language in data.languages()))
