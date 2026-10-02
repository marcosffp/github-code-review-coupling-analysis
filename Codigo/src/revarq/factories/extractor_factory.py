"""Escolhe o extrator de dependências pela linguagem do repositório (D8)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from revarq.adapters.extractors.dependency_cruiser_extractor import DependencyCruiserExtractor
from revarq.adapters.extractors.depends_extractor import DependsExtractor
from revarq.adapters.extractors.grimp_extractor import GrimpExtractor
from revarq.config.extractors_config import ExtractorsConfig
from revarq.domain.models.language import Language
from revarq.ports.command_runner import CommandRunner
from revarq.ports.dependency_extractor import DependencyExtractor

__all__ = ["ExtractorFactory"]


@dataclass(frozen=True, slots=True)
class _Context:
    """O que um construtor de extrator precisa para montar o adapter."""

    config: ExtractorsConfig
    runner: CommandRunner


type _Builder = Callable[[_Context], DependencyExtractor]


def _depends(context: _Context) -> DependencyExtractor:
    config = context.config
    return DependsExtractor(
        context.runner,
        config.java_executable,
        config.depends_jar,
        config.depends_heap,
        config.command_timeout_seconds,
    )


def _dependency_cruiser(context: _Context) -> DependencyExtractor:
    config = context.config
    # A versão do TypeScript fica no padrão do extrator: a seção [extractors] ainda não tem
    # uma chave para ela. O Container do Plano 5 deve adicioná-la e passá-la aqui.
    return DependencyCruiserExtractor(
        context.runner,
        config.npx_executable,
        config.dependency_cruiser_version,
        config.command_timeout_seconds,
    )


def _grimp(context: _Context) -> DependencyExtractor:
    return GrimpExtractor(context.runner, timeout_seconds=context.config.command_timeout_seconds)


_EXTRACTORS: Final[Mapping[Language, _Builder]] = MappingProxyType(
    {
        Language.JAVA: _depends,
        Language.TYPESCRIPT: _dependency_cruiser,
        Language.PYTHON: _grimp,
    }
)


class ExtractorFactory:
    """Entrega o extrator da linguagem, configurado pela seção ``[extractors]``."""

    def __init__(self, config: ExtractorsConfig, runner: CommandRunner) -> None:
        self._context = _Context(config, runner)

    def for_language(self, language: Language) -> DependencyExtractor:
        return _EXTRACTORS[language](self._context)
