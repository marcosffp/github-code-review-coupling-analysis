"""Resolução dos imports de arquivos Python contra a árvore de arquivos do repositório.

API pública (pura, sem leitura de disco nem de git):

- ``PythonImportResolver(files)``: ``files`` são os caminhos rastreados do commit. Os
  pacotes raiz saem de ``python_root_packages`` (as mesmas regras do extrator completo).
- ``out_edges(path, source)`` devolve ``OutEdges`` com os arquivos importados por
  ``path``, dado o código-fonte (``bytes`` ou ``str``). Nunca levanta por import que não
  resolve; erro de sintaxe vira ``OutEdges.error``.
- ``is_source(path)`` diz se o arquivo é um módulo de um pacote raiz (só esses têm arestas).

As regras seguem o grimp, que o extrator completo usa: só entram imports de pacotes raiz do
repositório (stdlib e terceiros são ignorados); todo import é cortado até o módulo conhecido
mais profundo (``import a.b.c`` onde ``c`` é um nome vira a aresta para ``a.b``); em
``from X import n``, ``n`` conta como módulo quando ``X.n`` é um arquivo e como nome (aresta
para ``X``) caso contrário; imports dentro de funções, ``try`` e ``if TYPE_CHECKING`` valem
igual; relativos partem do pacote do arquivo (o próprio pacote, se o arquivo é ``__init__``).
Um relativo que sobe além do topo do pacote vira ``Unresolved(workspace)``.
"""

import ast
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from revarq.domain.models.import_edges import OutEdges, Unresolved, UnresolvedKind
from revarq.domain.rules.python_root_packages import PythonPackage, python_root_packages

__all__ = ["PythonImportResolver"]

_SUFFIX = ".py"
_INIT = "__init__"


@dataclass(frozen=True, slots=True)
class _Statement:
    """Um ``import``/``from`` já normalizado: ``from {dots}{module} import {names}``."""

    level: int
    module: str
    names: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Module:
    name: str
    path: str
    is_package: bool


class PythonImportResolver:
    def __init__(self, files: Collection[str]) -> None:
        self._packages = {package.name for package in python_root_packages(files)}
        self._by_name: dict[str, _Module] = {}
        self._by_path: dict[str, _Module] = {}
        for package in python_root_packages(files):
            for module in _modules(package, files):
                self._by_name[module.name] = module
                self._by_path[module.path] = module

    def is_source(self, path: str) -> bool:
        return path in self._by_path

    def out_edges(self, path: str, source: bytes | str) -> OutEdges:
        module = self._by_path.get(path)
        if module is None:
            return OutEdges(path, (), ())
        try:
            statements = _statements(source)
        except SyntaxError as error:
            return OutEdges(path, (), (), f"syntax error: {error}")
        except ValueError as error:
            return OutEdges(path, (), (), f"invalid source: {error}")
        targets: set[str] = set()
        unresolved: set[Unresolved] = set()
        for statement in statements:
            self._resolve(module, statement, targets, unresolved)
        return OutEdges(path, tuple(targets), tuple(unresolved))

    def _resolve(
        self,
        module: _Module,
        statement: _Statement,
        targets: set[str],
        unresolved: set[Unresolved],
    ) -> None:
        base = self._base(module, statement)
        if base is None:
            example = "." * statement.level + statement.module
            unresolved.add(Unresolved(UnresolvedKind.WORKSPACE, example))
            return
        if statement.level == 0 and base.split(".")[0] not in self._packages:
            return
        for name in statement.names or ("",):
            full = f"{base}.{name}" if name and name != "*" else base
            found = self._deepest(full)
            if found is None:
                unresolved.add(Unresolved(UnresolvedKind.WORKSPACE, full))
            else:
                targets.add(found.path)

    def _base(self, module: _Module, statement: _Statement) -> str | None:
        if statement.level == 0:
            return statement.module
        parts = module.name.split(".")
        package_parts = parts if module.is_package else parts[:-1]
        keep = len(package_parts) - (statement.level - 1)
        if keep < 1:
            return None
        prefix = ".".join(package_parts[:keep])
        return f"{prefix}.{statement.module}" if statement.module else prefix

    def _deepest(self, dotted: str) -> _Module | None:
        parts = dotted.split(".")
        for size in range(len(parts), 0, -1):
            found = self._by_name.get(".".join(parts[:size]))
            if found is not None:
                return found
        return None


def _modules(package: PythonPackage, files: Collection[str]) -> Iterable[_Module]:
    prefix = f"{package.path}/"
    for path in files:
        if not path.startswith(prefix) or not path.endswith(_SUFFIX):
            continue
        parts = path.removeprefix(prefix).removesuffix(_SUFFIX).split("/")
        is_package = parts[-1] == _INIT
        if is_package:
            parts = parts[:-1]
        yield _Module(".".join([package.name, *parts]), path, is_package)


def _statements(source: bytes | str) -> list[_Statement]:
    statements: list[_Statement] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            statements.extend(_Statement(0, alias.name, ()) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names = tuple(alias.name for alias in node.names)
            statements.append(_Statement(node.level, node.module or "", names))
    return statements
