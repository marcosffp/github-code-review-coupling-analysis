"""Worker que roda o grimp num processo separado.

Uso: ``python -m revarq.adapters.extractors.grimp_worker <root> <nome>=<caminho> ...``.
Imprime ``{"edges": [[origem, destino], ...]}`` com caminhos relativos a ``<root>``.
O processo próprio isola ``sys.path``, a memória e o timeout do processo principal.
"""

import ast
import importlib.util
import json
import os
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import grimp
from grimp.exceptions import SourceSyntaxError

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.rules.python_root_packages import PythonPackage

__all__ = ["Collected", "collect_edges", "main"]

_USAGE = "usage: grimp_worker <root> <name>=<path> [<name>=<path> ...]"
_INVALID_ARGUMENTS = 2
_MAX_SYNTAX_RETRIES = 50


@dataclass(frozen=True, slots=True)
class Collected:
    """``unparsed`` são os arquivos com erro de sintaxe, trocados por arquivos vazios para o grafo
    sair mesmo assim (S2 mede a fração deles); ``scanned`` é o total de ``.py`` dos pacotes."""

    edges: list[tuple[str, str]]
    skipped: int
    unparsed: tuple[str, ...] = ()
    scanned: int = 0


def collect_edges(
    root: Path,
    packages: Sequence[PythonPackage],
    locations: Mapping[str, Path] | None = None,
) -> Collected:
    """Arestas arquivo→arquivo dos imports diretos entre módulos dos pacotes, ordenadas.

    Supõe que ``sys.path`` já enxerga os pacotes (``main`` cuida disso). Módulos sem
    arquivo ``.py`` (namespaces, extensões nativas) são contados em ``skipped``. ``locations``
    diz onde cada pacote está de fato no ``sys.path`` quando não é a pasta do repositório.
    """
    _require_packages_from_root(root, packages, locations)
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
        "unparsed": list(collected.unparsed),
        "scanned": collected.scanned,
    }
    print(json.dumps(document))
    return 0


def _collect_isolated(root: Path, packages: Sequence[PythonPackage]) -> Collected:
    """Roda ``collect_edges`` com só os pacotes pedidos importáveis, via symlinks.

    O ``sys.path`` recebe uma pasta temporária com um link por pacote; assim, arquivos
    soltos do repositório (``json.py``, ``textwrap.py``...) nunca ficam importáveis.

    Um arquivo com erro de sintaxe não derruba a extração (S2 mede a fração deles): ele é
    trocado por um arquivo vazio numa cópia em links do pacote, e o grafo sai com os demais.
    """
    scanned, unparsable = _scan(root, packages)
    for _attempt in range(_MAX_SYNTAX_RETRIES):
        try:
            collected = _collect_with(root, packages, unparsable)
        except _SyntaxInPackage as error:
            if error.path in unparsable:
                raise PermanentError(f"syntax error in {error.path}: {error.reason}") from error
            unparsable.add(error.path)
            continue
        return replace(collected, unparsed=tuple(sorted(unparsable)), scanned=scanned)
    raise PermanentError(f"more than {_MAX_SYNTAX_RETRIES} files with syntax errors")


class _SyntaxInPackage(Exception):
    def __init__(self, path: str, reason: str) -> None:
        super().__init__(path)
        self.path = path
        self.reason = reason


def _collect_with(root: Path, packages: Sequence[PythonPackage], unparsable: set[str]) -> Collected:
    with tempfile.TemporaryDirectory(prefix="revarq-grimp-path-") as links:
        locations: dict[str, Path] = {}
        for package in packages:
            target = (root / package.path).resolve()
            if any(path.startswith(f"{package.path}/") for path in unparsable):
                target = _mirror(root, package, unparsable, Path(links) / f".mirror-{package.name}")
            (Path(links) / package.name).symlink_to(target, True)
            locations[package.name] = target
        sys.path.insert(0, links)
        try:
            return collect_edges(root, packages, locations)
        except PermanentError as error:
            raise _as_syntax_error(root, packages, locations, error) from error
        finally:
            sys.path.remove(links)


def _scan(root: Path, packages: Sequence[PythonPackage]) -> tuple[int, set[str]]:
    """Total de arquivos ``.py`` dos pacotes e os que o ``ast`` não consegue ler."""
    scanned = 0
    unparsable: set[str] = set()
    for package in packages:
        base = (root / package.path).resolve()
        for folder, _dirs, names in os.walk(base):
            for name in sorted(names):
                if not name.endswith(".py"):
                    continue
                scanned += 1
                path = Path(folder) / name
                if not _parses(path):
                    unparsable.add(path.relative_to(root.resolve()).as_posix())
    return scanned, unparsable


def _parses(path: Path) -> bool:
    try:
        ast.parse(path.read_bytes())
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    except OSError:
        return True  # não ler não é erro de sintaxe; o grimp relata se for o caso
    return True


def _mirror(root: Path, package: PythonPackage, unparsable: set[str], target: Path) -> Path:
    """Cópia em links do pacote, com os arquivos ilegíveis trocados por arquivos vazios."""
    source = (root / package.path).resolve()
    for folder, dirs, names in os.walk(source):
        relative = Path(folder).relative_to(source)
        (target / relative).mkdir(parents=True, exist_ok=True)
        dirs.sort()
        for name in sorted(names):
            original = Path(folder) / name
            copy = target / relative / name
            repo_relative = (Path(package.path) / relative / name).as_posix()
            if repo_relative in unparsable:
                copy.write_bytes(b"")
            else:
                copy.symlink_to(original)
    return target


def _as_syntax_error(
    root: Path,
    packages: Sequence[PythonPackage],
    locations: Mapping[str, Path],
    error: PermanentError,
) -> Exception:
    """Transforma o erro de sintaxe do grimp em ``_SyntaxInPackage``; outros erros seguem."""
    text = str(error)
    marker = "syntax error in "
    if not text.startswith(marker):
        return error
    filename, _, reason = text.removeprefix(marker).partition(": ")
    for package in packages:
        base = locations.get(package.name)
        if base is None:
            continue
        try:
            inside = Path(filename).relative_to(base)
        except ValueError:
            continue
        return _SyntaxInPackage((Path(package.path) / inside).as_posix(), reason)
    return _SyntaxInPackage(filename, reason)


def _unresolved(module: str, file: str | None) -> set[str]:
    return set() if file is not None else {module}


def _require_packages_from_root(
    root: Path, packages: Sequence[PythonPackage], locations: Mapping[str, Path] | None = None
) -> None:
    """Falha se o nome do pacote resolve para outro lugar (módulo já carregado ou instalado)."""
    for package in packages:
        expected = (
            (root / package.path).resolve()
            if locations is None
            else locations[package.name].resolve()
        )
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
