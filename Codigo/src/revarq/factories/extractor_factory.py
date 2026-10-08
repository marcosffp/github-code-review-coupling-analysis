"""Escolhe o extrator de dependências pela linguagem do repositório (D8)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from revarq.adapters.extractors.dependency_cruiser_extractor import DependencyCruiserExtractor
from revarq.adapters.extractors.grimp_extractor import GrimpExtractor
from revarq.adapters.extractors.python_snapshot_extractor import PythonSnapshotExtractor
from revarq.adapters.extractors.typescript_snapshot_extractor import TypeScriptSnapshotExtractor
from revarq.config.extractors_config import ExtractorsConfig
from revarq.domain.models.language import Language
from revarq.ports.command_runner import CommandRunner
from revarq.ports.dependency_extractor import DependencyExtractor
from revarq.ports.snapshot_extractor import SnapshotExtractor

__all__ = ["ExtractorFactory"]


@dataclass(frozen=True, slots=True)
class _Context:
    """O que um construtor de extrator precisa para montar o adapter."""

    config: ExtractorsConfig
    runner: CommandRunner


type _Builder = Callable[[_Context], DependencyExtractor]
type _SnapshotBuilder = Callable[[_Context], SnapshotExtractor]


def _dependency_cruiser(context: _Context) -> DependencyCruiserExtractor:
    config = context.config
    return DependencyCruiserExtractor(
        context.runner,
        config.npx_executable,
        config.dependency_cruiser_version,
        config.command_timeout_seconds,
        typescript_version=config.typescript_version,
    )


def _grimp(context: _Context) -> GrimpExtractor:
    return GrimpExtractor(context.runner, timeout_seconds=context.config.command_timeout_seconds)


def _typescript_snapshot(context: _Context) -> SnapshotExtractor:
    return TypeScriptSnapshotExtractor(_dependency_cruiser(context))


def _python_snapshot(context: _Context) -> SnapshotExtractor:
    return PythonSnapshotExtractor(_grimp(context))


_EXTRACTORS: Final[Mapping[Language, _Builder]] = MappingProxyType(
    {
        Language.TYPESCRIPT: _dependency_cruiser,
        Language.PYTHON: _grimp,
    }
)


_SNAPSHOT_EXTRACTORS: Final[Mapping[Language, _SnapshotBuilder]] = MappingProxyType(
    {
        Language.TYPESCRIPT: _typescript_snapshot,
        Language.PYTHON: _python_snapshot,
    }
)


class ExtractorFactory:
    """Entrega o extrator da linguagem, configurado pela seção ``[extractors]``."""

    def __init__(self, config: ExtractorsConfig, runner: CommandRunner) -> None:
        self._context = _Context(config, runner)

    def for_language(self, language: Language) -> DependencyExtractor:
        return _EXTRACTORS[language](self._context)

    def snapshot_for_language(self, language: Language) -> SnapshotExtractor:
        """Extrator de snapshot da linguagem: a mesma ferramenta e o registro dos não resolvidos."""
        return _SNAPSHOT_EXTRACTORS[language](self._context)
