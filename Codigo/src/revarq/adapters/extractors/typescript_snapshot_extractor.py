"""Extração completa de um snapshot TypeScript: dependency-cruiser mais o resolvedor puro.

O dependency-cruiser aceita **um** ``--ts-config`` por execução (o ``tsconfig.json`` da raiz), então
ele não resolve ``paths`` e ``baseUrl`` de pacotes aninhados, nem ``imports`` (``#alias``) de
``package.json``, nem nomes de pacotes de workspace sem ``node_modules``. Rodar a ferramenta uma
vez por pacote custaria uma execução por tsconfig e quebraria os imports entre pacotes, então
a execução continua única e este extrator refaz a resolução só do que a ferramenta devolveu como
``couldNotResolve``, com o ``TsImportResolver`` compartilhado com a extração local ao diff
(``tsconfig`` mais próximo de cada arquivo, ``package.json`` ``exports`` e ``imports``,
workspace sem ``node_modules``). O que a ferramenta resolveu é aceito como veio.

Limite conhecido: um import que o dependency-cruiser **resolveu** com o ``tsconfig`` da raiz, mas
que o ``tsconfig`` mais próximo apontaria para outro arquivo, fica com o alvo da ferramenta; a
divergência entre as duas resoluções é o que a tarefa 408 mede.
"""

from collections.abc import Collection
from pathlib import Path
from typing import Any, Final

from revarq.adapters.extractors.dependency_cruiser_extractor import (
    DependencyCruiserExtractor,
    local_target,
    module_dependencies,
    module_source,
)
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.import_edges import Unresolved
from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.rules.ts_import_resolver import TsImportResolver, config_paths

__all__ = ["TypeScriptSnapshotExtractor"]

_MAX_CONFIG_BYTES: Final = 2 * 1024 * 1024


class TypeScriptSnapshotExtractor:
    def __init__(self, cruiser: DependencyCruiserExtractor) -> None:
        self._cruiser = cruiser

    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        modules = self._cruiser.cruise(root, files)
        resolver = TsImportResolver(files, _read_configs(root, files))
        edges: set[FileEdge] = set()
        unresolved: set[UnresolvedImport] = set()
        for module in modules:
            source = module_source(module)
            if source is not None:
                _collect(source, module, resolver, edges, unresolved)
        return SnapshotExtraction(self._cruiser.tool, tuple(edges), tuple(unresolved))


def _collect(
    source: str,
    module: dict[str, Any],
    resolver: TsImportResolver,
    edges: set[FileEdge],
    unresolved: set[UnresolvedImport],
) -> None:
    for dependency in module_dependencies(module):
        if dependency.get("coreModule"):
            continue
        if dependency.get("couldNotResolve"):
            result = _re_resolve(source, dependency, resolver)
        else:
            result = local_target(dependency)
        _record(source, result, edges, unresolved)


def _re_resolve(
    source: str, dependency: dict[str, Any], resolver: TsImportResolver
) -> str | Unresolved | None:
    specifier = dependency.get("module")
    if not isinstance(specifier, str):
        return None
    return resolver.resolve(source, specifier)


def _record(
    source: str,
    result: str | Unresolved | None,
    edges: set[FileEdge],
    unresolved: set[UnresolvedImport],
) -> None:
    if isinstance(result, str):
        if result != source:
            edges.add(FileEdge(source, result))
    elif result is not None:
        unresolved.add(UnresolvedImport(source, result.kind, result.example))


def _read_configs(root: Path, files: Collection[str]) -> dict[str, str]:
    texts: dict[str, str] = {}
    for path in config_paths(files):
        text = _read_text(root / path)
        if text is not None:
            texts[path] = text
    return texts


def _read_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > _MAX_CONFIG_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace").removeprefix("﻿")
    except OSError:
        return None
