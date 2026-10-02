"""Detector de módulos da linguagem dos repositórios do integrante."""

from collections.abc import Callable, Sequence
from pathlib import Path

from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.ports.module_layout_detector import ModuleLayoutDetector

__all__ = ["RosterLayoutDetector"]


class RosterLayoutDetector:
    """Escolhe o detector pela linguagem do roster, no momento em que é usado.

    A tabela 2.1 dá a cada integrante uma única linguagem, e a porta do detector não recebe a
    linguagem. Mais de uma linguagem no roster quebra o contrato e falha já na construção. Sem
    repositórios o detector nunca é chamado, e se for, a chamada falha.
    """

    def __init__(
        self,
        records: Sequence[RepositoryRecord],
        detector_for: Callable[[Language], ModuleLayoutDetector],
    ) -> None:
        self._languages = sorted({record.language for record in records}, key=lambda it: it.value)
        if len(self._languages) > 1:
            raise ContractViolation(_message(self._languages))
        self._detector_for = detector_for

    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        if not self._languages:
            raise ContractViolation(_message(self._languages))
        return self._detector_for(self._languages[0]).detect(root, files)


def _message(languages: Sequence[Language]) -> str:
    names = ", ".join(language.value for language in languages) or "none"
    return f"a member must have a single language, found: {names}"
