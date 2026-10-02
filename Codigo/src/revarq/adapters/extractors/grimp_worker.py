"""Worker que roda o grimp num processo separado.

Uso: ``python -m revarq.adapters.extractors.grimp_worker <root> <nome>=<caminho> ...``.
Imprime ``{"edges": [[origem, destino], ...]}`` com caminhos relativos a ``<root>``.
O processo próprio isola ``sys.path``, a memória e o timeout do processo principal.
"""

import importlib.util
import json
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import grimp
from grimp.exceptions import SourceSyntaxError

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.rules.python_root_packages import PythonPackage

__all__ = ["Collected", "collect_edges", "main"]

_USAGE = "usage: grimp_worker <root> <name>=<path> [<name>=<path> ...]"
_INVALID_ARGUMENTS = 2


@dataclass(frozen=True, slots=True)
class Collected:
    edges: list[tuple[str, str]]
    skipped: int


def collect_edges(root: Path, packages: Sequence[PythonPackage]) -> Collected:
    """Arestas arquivo→arquivo dos imports diretos entre módulos dos pacotes, ordenadas.

    Supõe que ``sys.path`` já enxerga os pacotes (``main`` cuida disso). Módulos sem
    arquivo ``.py`` (namespaces, extensões nativas) são contados em ``skipped``.
    """
    _require_packages_from_root(root, packages)
    graph = _build_graph(root, packages)
    edges: set[tuple[str, str]] = set()
    unresolved: set[str] = set()
    for module in sorted(graph.modules):
        source = _module_file(root, packages, module)
        for imported in sorted(graph.find_modules_directly_imported_by(module)):
            target = _module_file(root, packages, imported)
            if source is not None and target is not None and source != target:
                edges.add((source, target))
            unresolved.update(_unresolved(module, source), _unresolved(imported, target))
    return Collected(sorted(edges), len(unresolved))


def main(argv: Sequence[str]) -> int:
    try:
        root, packages = _parse_arguments(argv)
    except ContractViolation:
        print(_USAGE, file=sys.stderr)
        return _INVALID_ARGUMENTS
    try:
        collected = _collect_isolated(root, packages)
    except PermanentError as error:
        print(error, file=sys.stderr)
        return 1
    document = {
        "edges": [list(edge) for edge in collected.edges],
        "grimp_version": grimp.__version__,
        "skipped": collected.skipped,
    }
    print(json.dumps(document))
    return 0


def _collect_isolated(root: Path, packages: Sequence[PythonPackage]) -> Collected:
    """Roda ``collect_edges`` com só os pacotes pedidos importáveis, via symlinks.

    O ``sys.path`` recebe uma pasta temporária com um link por pacote; assim, arquivos
    soltos do repositório (``json.py``, ``textwrap.py``...) nunca ficam importáveis.
    """
    with tempfile.TemporaryDirectory(prefix="revarq-grimp-path-") as links:
        for package in packages:
            (Path(links) / package.name).symlink_to((root / package.path).resolve(), True)
        sys.path.insert(0, links)
        return collect_edges(root, packages)


def _unresolved(module: str, file: str | None) -> set[str]:
    return set() if file is not None else {module}


def _require_packages_from_root(root: Path, packages: Sequence[PythonPackage]) -> None:
    """Falha se o nome do pacote resolve para outro lugar (módulo já carregado ou instalado)."""
    for package in packages:
        expected = (root / package.path).resolve()
        if expected not in _import_locations(package.name):
            raise PermanentError(
                f"root package {package.name!r} does not resolve to {package.path}; "
                "its name clashes with an already importable module"
            )


def _import_locations(name: str) -> list[Path]:
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return []
    locations = spec.submodule_search_locations if spec else None
    return [Path(location).resolve() for location in locations or ()]


def _build_graph(root: Path, packages: Sequence[PythonPackage]) -> grimp.ImportGraph:
    try:
        return grimp.build_graph(
            *(package.name for package in packages),
            include_external_packages=False,
            cache_dir=None,
        )
    except SourceSyntaxError as error:
        raise PermanentError(
            f"syntax error in {_relative(root, error.filename)}: {error}"
        ) from error


def _relative(root: Path, filename: str) -> str:
    try:
        return Path(filename).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return filename


def _parse_arguments(argv: Sequence[str]) -> tuple[Path, list[PythonPackage]]:
    if len(argv) < 2:  # noqa: PLR2004 - root e ao menos um pacote
        raise ContractViolation("expected a root and at least one package")
    return Path(argv[0]), [_parse_package(item) for item in argv[1:]]


def _parse_package(item: str) -> PythonPackage:
    name, separator, path = item.partition("=")
    if not separator or not name or not path:
        raise ContractViolation(f"invalid package argument: {item!r}")
    return PythonPackage(name, path)


def _module_file(root: Path, packages: Sequence[PythonPackage], module: str) -> str | None:
    """Arquivo do módulo relativo a ``root``; ``None`` se não for um arquivo ``.py`` do pacote."""
    for package in packages:
        if module != package.name and not module.startswith(f"{package.name}."):
            continue
        rest = module.removeprefix(package.name).strip(".")
        return _existing_file(root, package.path, rest)
    return None


def _existing_file(root: Path, package_path: str, rest: str) -> str | None:
    base = f"{package_path}/{rest.replace('.', '/')}" if rest else package_path
    for candidate in (f"{base}/__init__.py", f"{base}.py"):
        if (root / candidate).is_file():
            return candidate
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
