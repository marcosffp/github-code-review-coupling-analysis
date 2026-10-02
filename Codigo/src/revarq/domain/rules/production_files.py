"""Contrato dos classificadores de arquivos de código de produção."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Protocol

from revarq.domain.models.language import Language
from revarq.domain.rules.java_production_files import JavaProductionFiles
from revarq.domain.rules.python_production_files import PythonProductionFiles
from revarq.domain.rules.typescript_production_files import TypeScriptProductionFiles

__all__ = ["ProductionFileClassifier", "production_files_for"]


class ProductionFileClassifier(Protocol):
    def is_production(self, path: str) -> bool: ...


_CLASSIFIERS: Mapping[Language, ProductionFileClassifier] = MappingProxyType(
    {
        Language.JAVA: JavaProductionFiles(),
        Language.TYPESCRIPT: TypeScriptProductionFiles(),
        Language.PYTHON: PythonProductionFiles(),
    }
)


def production_files_for(language: Language) -> ProductionFileClassifier:
    return _CLASSIFIERS[language]
