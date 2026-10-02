"""Imports entre pacotes do workspace que o dependency-cruiser não resolve.

Sem ``node_modules``, ``import "@acme/ui"`` de um pacote irmão chega como
``couldNotResolve``. Aqui o nome vira o arquivo de entrada do pacote.
"""

from collections.abc import Collection
from dataclasses import dataclass

from revarq.adapters.modules.ts_workspace_packages import WorkspacePackage

__all__ = ["WorkspaceImports", "WorkspaceTarget"]

_SUBPATH_SUFFIXES = (".ts", ".tsx", "/index.ts", "/index.tsx", "/index.mts")
_ESM_EXTENSIONS = (".js", ".mjs", ".cjs")
_SOURCE_DIRECTORY = "src"


@dataclass(frozen=True, slots=True)
class WorkspaceTarget:
    """Import cujo nome é de um pacote do workspace; ``path`` é ``None`` se não resolveu."""

    path: str | None


class WorkspaceImports:
    def __init__(self, packages: Collection[WorkspacePackage], tracked: Collection[str]) -> None:
        named = (package for package in packages if package.name is not None)
        # Nome mais longo primeiro: ``core/inner`` vence ``core``. Desempate pelo caminho.
        self._packages = tuple(
            sorted(named, key=lambda package: (-len(package.name or ""), package.path))
        )
        self._tracked = frozenset(tracked)

    def resolve(self, module: str) -> WorkspaceTarget | None:
        """``None`` se ``module`` não é de um pacote do workspace (ex.: npm)."""
        for package in self._packages:
            subpath = _subpath(module, package.name or "")
            if subpath is not None:
                return WorkspaceTarget(self._target(package, subpath))
        return None

    def _target(self, package: WorkspacePackage, subpath: str) -> str | None:
        if not subpath:
            return package.entry
        return next(
            (c for c in _candidates(package.path, _without_esm(subpath)) if c in self._tracked),
            None,
        )


def _subpath(module: str, name: str) -> str | None:
    """``""`` para ``name``, o resto para ``name/resto``; ``None`` se não for do pacote.

    O nome inclui o escopo (``@acme/ui``), então o teste é por prefixo do nome inteiro.
    """
    if module == name:
        return ""
    prefix = f"{name}/"
    if module.startswith(prefix) and len(module) > len(prefix):
        return module.removeprefix(prefix)
    return None


def _candidates(directory: str, subpath: str) -> list[str]:
    bases = (f"{directory}/{_SOURCE_DIRECTORY}/{subpath}", f"{directory}/{subpath}")
    return [base + suffix for base in bases for suffix in _SUBPATH_SUFFIXES]


def _without_esm(subpath: str) -> str:
    """Import ESM aponta para ``.js``; o arquivo rastreado é a fonte ``.ts``."""
    for extension in _ESM_EXTENSIONS:
        if subpath.endswith(extension) and len(subpath) > len(extension):
            return subpath.removesuffix(extension)
    return subpath
