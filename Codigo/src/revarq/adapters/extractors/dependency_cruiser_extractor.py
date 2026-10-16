"""Extrator de dependências TypeScript arquivo a arquivo com o dependency-cruiser.

Requer Node ``^22 || ^24 || >=26``. O dependency-cruiser não embute o TypeScript:
sem ele, os arquivos ``.ts`` são ignorados em silêncio. Por isso o ``npx`` instala o
``typescript`` ao lado (5.x: a reescrita nativa, 7, não tem a API de compilador em JS
que o dependency-cruiser usa) e o extrator falha se nenhum arquivo TypeScript for lido.
"""

import json
import re
from collections.abc import Callable, Collection
from pathlib import Path, PurePosixPath
from typing import Any

from revarq.adapters.extractors.npx_prefix import npx_prefix
from revarq.adapters.extractors.workspace_imports import WorkspaceImports
from revarq.adapters.modules.ts_workspace_packages import WorkspacePackage, workspace_packages
from revarq.domain.errors import PermanentError
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.ports.command_runner import CommandResult, CommandRunner

__all__ = [
    "DEFAULT_TYPESCRIPT_VERSION",
    "DependencyCruiserExtractor",
    "canonical_path",
    "local_target",
    "module_dependencies",
    "module_source",
]

DEFAULT_TYPESCRIPT_VERSION = "5.9.3"
_TSCONFIG = "tsconfig.json"
_TSCONFIG_COPY = "tsconfig.revarq.json"
_TSCONFIG_ERROR_CODES = ("TS6053", "TS5083", "TS18003")
_TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
_DECLARATION_SUFFIXES = (".d.ts", ".d.mts", ".d.cts")


class DependencyCruiserExtractor:
    def __init__(  # noqa: PLR0913, PLR0917 - assinatura definida pelo plano
        self,
        runner: CommandRunner,
        npx: str,
        version: str,
        timeout_seconds: float,
        typescript_version: str = DEFAULT_TYPESCRIPT_VERSION,
        packages: Callable[
            [Path, Collection[str]], tuple[WorkspacePackage, ...]
        ] = workspace_packages,
    ) -> None:
        self._runner = runner
        self._npx = npx
        self._version = version
        self._timeout_seconds = timeout_seconds
        self._typescript_version = typescript_version
        self._packages = packages

    @property
    def tool(self) -> str:
        """Nome e versões da ferramenta, como gravados no ``extrator`` das arestas."""
        return f"dependency-cruiser {self._version} (typescript {self._typescript_version})"

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        # Antes da ferramenta: um manifesto inválido não gasta a chamada ao npx.
        imports = WorkspaceImports(self._packages(root, files), files)
        modules = self.cruise(root, files)
        edges, unresolved = _edges(modules, imports)
        return Extraction(self.tool, edges, unresolved)

    def cruise(self, root: Path, files: tuple[str, ...]) -> list[Any]:
        """Roda a ferramenta uma vez e devolve os ``modules`` da saída JSON, já validados.

        É a mesma execução de ``extract`` (um ``--ts-config``, o da raiz); o extrator de snapshot
        usa estes módulos e resolve por conta própria o que a ferramenta não resolveu.
        """
        try:
            result = self._runner.run(self._command(files), root, self._timeout_seconds)
        except PermanentError as error:
            if _TSCONFIG not in files or not _is_tsconfig_error(str(error)):
                raise
            result = self._run_without_extends(root, files)
        modules = _modules(result.stdout)
        _require_typescript_analysed(files, modules)
        return modules

    def _run_without_extends(self, root: Path, files: tuple[str, ...]) -> CommandResult:
        """Repete a execução com o tsconfig do projeto sem o ``extends`` que não resolve.

        Um tsconfig que estende um pacote de ``node_modules`` (não instalado no checkout) aborta o
        TypeScript. O ``paths``/``baseUrl`` do próprio projeto é o que resolve os aliases (``#/``,
        ``@/``), então ele é mantido numa cópia temporária; sem ela (ilegível ou ausente), roda
        sem ``--ts-config`` e o que não resolver aparece como import não resolvido.
        """
        copy = _without_extends(root / _TSCONFIG)
        if copy is None:
            return self._runner.run(
                self._command(files, ts_config=None), root, self._timeout_seconds
            )
        target = root / _TSCONFIG_COPY
        target.write_text(copy, encoding="utf-8")
        try:
            return self._runner.run(
                self._command(files, ts_config=_TSCONFIG_COPY), root, self._timeout_seconds
            )
        finally:
            target.unlink(missing_ok=True)

    def _command(self, files: tuple[str, ...], *, ts_config: str | None = _TSCONFIG) -> list[str]:
        ts_config_args = ["--ts-config", ts_config] if ts_config and _TSCONFIG in files else []
        return [
            self._npx,
            "--yes",
            "--prefix",
            npx_prefix(),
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
            *ts_config_args,
            ".",
        ]


_JSONC_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.DOTALL)
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def _without_extends(path: Path) -> str | None:
    """Conteúdo do tsconfig (JSONC) sem ``extends``; ``None`` se ilegível."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    plain = _JSONC_TOKEN.sub(lambda m: m.group(0) if m.group(0).startswith('"') else " ", text)
    try:
        document = json.loads(_TRAILING_COMMA.sub(r"\1", plain))
    except ValueError:
        return None
    if not isinstance(document, dict):
        return None
    document.pop("extends", None)
    return json.dumps(document)


def _is_tsconfig_error(message: str) -> bool:
    """Erro do TypeScript ao ler o tsconfig: ``extends`` ou arquivo referenciado inexistente."""
    return any(code in message for code in _TSCONFIG_ERROR_CODES)


def _modules(stdout: str) -> list[Any]:
    try:
        document = json.loads(stdout)
    except ValueError as error:
        raise PermanentError(f"invalid dependency-cruiser output: {error}") from error
    modules = document.get("modules") if isinstance(document, dict) else None
    if not isinstance(modules, list):
        raise PermanentError("invalid dependency-cruiser output: 'modules' is not a list")
    return modules


def _edges(modules: list[Any], imports: WorkspaceImports) -> tuple[tuple[FileEdge, ...], int]:
    """Arestas ordenadas, sem repetição nem laço, e os imports de workspace sem arquivo.

    Esses imports são contados por par distinto (arquivo de origem, especificador).
    """
    edges: set[FileEdge] = set()
    unresolved: set[tuple[str, str]] = set()
    for module in modules:
        source = module_source(module)
        for dependency in module_dependencies(module):
            target, specifier = _dependency_target(dependency, imports)
            if target is None or source is None:
                if specifier is not None:
                    unresolved.add((module["source"], specifier))
            elif target != source:
                edges.add(FileEdge(source, target))
    return tuple(sorted(edges)), len(unresolved)


def _dependency_target(
    dependency: dict[str, Any], imports: WorkspaceImports
) -> tuple[str | None, str | None]:
    """Destino da dependência e, se era import de workspace, o especificador."""
    if not dependency.get("couldNotResolve"):
        return local_target(dependency), None
    module = dependency.get("module")
    workspace = imports.resolve(module) if isinstance(module, str) else None
    if workspace is None:
        return None, None
    return workspace.path, module


def module_source(module: object) -> str | None:
    if not isinstance(module, dict) or not isinstance(module.get("source"), str):
        raise PermanentError("invalid dependency-cruiser output: module without a source")
    return canonical_path(module["source"])


def module_dependencies(module: dict[str, Any]) -> list[dict[str, Any]]:
    dependencies = module.get("dependencies", [])
    if not isinstance(dependencies, list) or not all(isinstance(d, dict) for d in dependencies):
        raise PermanentError("invalid dependency-cruiser output: bad 'dependencies'")
    return dependencies


def local_target(dependency: dict[str, Any]) -> str | None:
    resolved = dependency.get("resolved")
    types = dependency.get("dependencyTypes", [])
    if (
        not isinstance(resolved, str)
        or dependency.get("couldNotResolve")
        or dependency.get("coreModule")
        or (isinstance(types, list) and any(_is_npm(kind) for kind in types))
    ):
        return None
    return canonical_path(resolved)


def _is_npm(kind: object) -> bool:
    return isinstance(kind, str) and kind.startswith("npm")


def _is_typescript(path: str) -> bool:
    return path.endswith(_TS_SUFFIXES) and not path.endswith(_DECLARATION_SUFFIXES)


def _require_typescript_analysed(files: tuple[str, ...], modules: list[Any]) -> None:
    if not any(_is_typescript(path) for path in files):
        return
    if not any(_is_typescript(module["source"]) for module in modules):
        raise PermanentError("dependency-cruiser analysed no TypeScript files")


def canonical_path(raw: str) -> str | None:
    """Caminho canônico separado por ``/``; ``None`` se vazio ou fora da raiz (descartado)."""
    parts = PurePosixPath(raw.replace("\\", "/")).parts
    if not parts or parts[0] == "/" or ".." in parts:
        return None
    return "/".join(parts)
