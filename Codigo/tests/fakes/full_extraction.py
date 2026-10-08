"""Extração completa de referência para os testes de equivalência da extração local ao diff.

Lê **todos** os arquivos de código do commit direto do git (``git show``, sem passar pelo
``GitObjectReader``) e resolve com os mesmos resolvedores do domínio. É a "extração completa"
simples do teste; a comparação com grimp e dependency-cruiser reais é a do gate G6.
"""

from pathlib import Path

from revarq.adapters.extractors.ts_import_lister import ImportLister
from revarq.domain.models.import_edges import OutEdges
from revarq.domain.rules.python_import_resolver import PythonImportResolver
from revarq.domain.rules.ts_import_resolver import TsImportResolver, config_paths
from tests.fakes.git_repository import git

__all__ = ["full_out_edges"]

_TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")


def full_out_edges(repo: Path, commit: str, lister: ImportLister) -> dict[str, OutEdges]:
    files = tuple(git(repo, "ls-tree", "-r", "--name-only", commit).splitlines())
    result: dict[str, OutEdges] = {}
    python = PythonImportResolver(files)
    for path in (path for path in files if path.endswith(".py")):
        result[path] = python.out_edges(path, _show(repo, commit, path))
    typescript = [path for path in files if path.endswith(_TS_SUFFIXES)]
    configs = {path: _show(repo, commit, path) for path in config_paths(files)}
    resolver = TsImportResolver(files, configs)
    imports = lister.list_imports({path: _show(repo, commit, path) for path in typescript})
    for path in typescript:
        result[path] = resolver.resolve_all(path, imports[path])
    return result


def _show(repo: Path, commit: str, path: str) -> str:
    return git(repo, "show", f"{commit}:{path}")
