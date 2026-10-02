"""Escolhe o detector de módulos (D2) pela linguagem do repositório."""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from revarq.adapters.modules.maven_gradle_layout import MavenGradleLayout
from revarq.adapters.modules.python_package_layout import PythonPackageLayout
from revarq.adapters.modules.ts_workspace_layout import TsWorkspaceLayout
from revarq.domain.models.language import Language
from revarq.ports.module_layout_detector import ModuleLayoutDetector

__all__ = ["ModuleLayoutFactory"]

type _Builder = Callable[[], ModuleLayoutDetector]

_DETECTORS: Final[Mapping[Language, _Builder]] = MappingProxyType(
    {
        Language.JAVA: MavenGradleLayout,
        Language.TYPESCRIPT: TsWorkspaceLayout,
        Language.PYTHON: PythonPackageLayout,
    }
)


class ModuleLayoutFactory:
    """Entrega o detector de módulos da linguagem."""

    def for_language(self, language: Language) -> ModuleLayoutDetector:
        return _DETECTORS[language]()
