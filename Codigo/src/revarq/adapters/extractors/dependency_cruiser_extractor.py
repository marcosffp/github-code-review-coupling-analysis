"""Extrator de dependências TypeScript arquivo a arquivo com o dependency-cruiser.

Requer Node ``^22 || ^24 || >=26``. O dependency-cruiser não embute o TypeScript:
sem ele, os arquivos ``.ts`` são ignorados em silêncio. Por isso o ``npx`` instala o
``typescript`` ao lado (5.x: a reescrita nativa, 7, não tem a API de compilador em JS
que o dependency-cruiser usa) e o extrator falha se nenhum arquivo TypeScript for lido.
"""

import json
from pathlib import Path, PurePosixPath
from typing import Any

from revarq.domain.errors import PermanentError
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.ports.command_runner import CommandRunner

__all__ = ["DEFAULT_TYPESCRIPT_VERSION", "DependencyCruiserExtractor"]

DEFAULT_TYPESCRIPT_VERSION = "5.9.3"
_TSCONFIG = "tsconfig.json"
_TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
_DECLARATION_SUFFIXES = (".d.ts", ".d.mts", ".d.cts")


class DependencyCruiserExtractor:
    def __init__(
        self,
        runner: CommandRunner,
        npx: str,
        version: str,
        timeout_seconds: float,
        typescript_version: str = DEFAULT_TYPESCRIPT_VERSION,
    ) -> None:
        self._runner = runner
        self._npx = npx
        self._version = version
        self._timeout_seconds = timeout_seconds
        self._typescript_version = typescript_version

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        result = self._runner.run(self._command(files), root, self._timeout_seconds)
        modules = _modules(result.stdout)
        edges = _edges(modules)
        _require_typescript_analysed(files, modules)
        tool = f"dependency-cruiser {self._version} (typescript {self._typescript_version})"
        return Extraction(tool, edges)

    def _command(self, files: tuple[str, ...]) -> list[str]:
        ts_config = ["--ts-config", _TSCONFIG] if _TSCONFIG in files else []
        return [
            self._npx,
            "--yes",
            "-p",
            f"typescript@{self._typescript_version}",
            "-p",
            f"dependency-cruiser@{self._version}",
            "--",
            "dependency-cruiser",
            "--no-config",
            "--output-type",
            "json",
            "--do-not-follow",
            "node_modules",
            "--exclude",
            "(^|/)node_modules/",
            "--ts-pre-compilation-deps",
            *ts_config,
            ".",
        ]


def _modules(stdout: str) -> list[Any]:
    try:
        document = json.loads(stdout)
    except ValueError as error:
        raise PermanentError(f"invalid dependency-cruiser output: {error}") from error
    modules = document.get("modules") if isinstance(document, dict) else None
    if not isinstance(modules, list):
        raise PermanentError("invalid dependency-cruiser output: 'modules' is not a list")
    return modules


def _edges(modules: list[Any]) -> tuple[FileEdge, ...]:
    edges: set[FileEdge] = set()
    for module in modules:
        source = _module_source(module)
        for dependency in _dependencies(module):
            target = _local_target(dependency)
            if source is not None and target is not None:
                edges.add(FileEdge(source, target))
    return tuple(sorted(edges))


def _module_source(module: object) -> str | None:
    if not isinstance(module, dict) or not isinstance(module.get("source"), str):
        raise PermanentError("invalid dependency-cruiser output: module without a source")
    return _canonical(module["source"])


def _dependencies(module: dict[str, Any]) -> list[dict[str, Any]]:
    dependencies = module.get("dependencies", [])
    if not isinstance(dependencies, list) or not all(isinstance(d, dict) for d in dependencies):
        raise PermanentError("invalid dependency-cruiser output: bad 'dependencies'")
    return dependencies


def _local_target(dependency: dict[str, Any]) -> str | None:
    resolved = dependency.get("resolved")
    types = dependency.get("dependencyTypes", [])
    if (
        not isinstance(resolved, str)
        or dependency.get("couldNotResolve")
        or dependency.get("coreModule")
        or (isinstance(types, list) and any(_is_npm(kind) for kind in types))
    ):
        return None
    return _canonical(resolved)


def _is_npm(kind: object) -> bool:
    return isinstance(kind, str) and kind.startswith("npm")


def _is_typescript(path: str) -> bool:
    return path.endswith(_TS_SUFFIXES) and not path.endswith(_DECLARATION_SUFFIXES)


def _require_typescript_analysed(files: tuple[str, ...], modules: list[Any]) -> None:
    if not any(_is_typescript(path) for path in files):
        return
    if not any(_is_typescript(module["source"]) for module in modules):
        raise PermanentError("dependency-cruiser analysed no TypeScript files")


def _canonical(raw: str) -> str | None:
    """Caminho canônico separado por ``/``; ``None`` se vazio ou fora da raiz (descartado)."""
    parts = PurePosixPath(raw.replace("\\", "/")).parts
    if not parts or parts[0] == "/" or ".." in parts:
        return None
    return "/".join(parts)
