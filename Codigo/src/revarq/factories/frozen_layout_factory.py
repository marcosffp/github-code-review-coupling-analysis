"""Escolhe o construtor do layout de módulos congelado (protocolo 6.1) pela linguagem."""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from revarq.adapters.modules.python_frozen_layout import PythonFrozenLayout
from revarq.adapters.modules.ts_frozen_layout import TsFrozenLayout
from revarq.domain.models.language import Language
from revarq.ports.frozen_layout_builder import FrozenLayoutBuilder

__all__ = ["FrozenLayoutFactory"]

type _Builder = Callable[[], FrozenLayoutBuilder]

_BUILDERS: Final[Mapping[Language, _Builder]] = MappingProxyType(
    {
        Language.TYPESCRIPT: TsFrozenLayout,
        Language.PYTHON: PythonFrozenLayout,
    }
)


class FrozenLayoutFactory:
    """Entrega o construtor de layout congelado da linguagem."""

    def for_language(self, language: Language) -> FrozenLayoutBuilder:
        return _BUILDERS[language]()
