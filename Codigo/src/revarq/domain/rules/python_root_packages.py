"""Pacotes raiz do D2 Python, a partir dos arquivos rastreados."""

import keyword
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_blank, require_relative_path
from revarq.domain.rules.python_production_files import is_excluded_directory

__all__ = ["PythonPackage", "direct_subpackages", "python_root_packages"]

_INIT = "__init__.py"
_SRC = "src"
_SRC_DEPTH = 2


@dataclass(frozen=True, slots=True, order=True)
class PythonPackage:
    name: str
    path: str

    def __post_init__(self) -> None:
        require_non_blank(self.name, "package name")
        require_relative_path(self.path, "package path")


def python_root_packages(files: Collection[str]) -> tuple[PythonPackage, ...]:
    """Pastas com ``__init__.py`` na raiz ou em ``src/``, ordenadas por nome."""
    packages = sorted(_root_candidates(files))
    _require_unique_names(packages)
    return tuple(packages)


def direct_subpackages(package: PythonPackage, files: Collection[str]) -> tuple[PythonPackage, ...]:
    """Subpacotes diretos do pacote, com nome pontuado, ordenados por nome.

    Nomes que não são identificadores Python são ignorados. Subpacotes de testes ou
    docs são mantidos aqui e removidos depois por ``production_layout``.
    """
    prefix = f"{package.path}/"
    inside = (path.removeprefix(prefix) for path in files if path.startswith(prefix))
    children = {name for name in _direct_names(inside) if _is_package_name(name)}
    return tuple(
        PythonPackage(f"{package.name}.{child}", f"{package.path}/{child}")
        for child in sorted(children)
    )


def _init_parents(paths: Iterable[str]) -> Iterable[tuple[str, ...]]:
    for path in paths:
        *directories, filename = path.split("/")
        if filename == _INIT and directories:
            yield tuple(directories)


def _direct_names(paths: Iterable[str]) -> Iterable[str]:
    return (parts[0] for parts in _init_parents(paths) if len(parts) == 1)


def _root_candidates(files: Collection[str]) -> set[PythonPackage]:
    candidates: set[PythonPackage] = set()
    for parts in _init_parents(files):
        package = _root_package(parts)
        if package is not None and _is_root_name(package.name):
            candidates.add(package)
    return _without_src_container(candidates)


def _without_src_container(candidates: set[PythonPackage]) -> set[PythonPackage]:
    has_src_packages = any(package.path.startswith(f"{_SRC}/") for package in candidates)
    if not has_src_packages:
        return candidates
    return {package for package in candidates if package.path != _SRC}


def _root_package(directories: tuple[str, ...]) -> PythonPackage | None:
    if len(directories) == 1:
        return PythonPackage(directories[0], directories[0])
    if len(directories) == _SRC_DEPTH and directories[0] == _SRC:
        return PythonPackage(directories[1], "/".join(directories))
    return None


def _is_package_name(name: str) -> bool:
    return name.isidentifier() and not keyword.iskeyword(name)


def _is_root_name(name: str) -> bool:
    return _is_package_name(name) and not is_excluded_directory(name)


def _require_unique_names(packages: list[PythonPackage]) -> None:
    seen: set[str] = set()
    for package in packages:
        if package.name in seen:
            raise ContractViolation(f"duplicate root package name: {package.name!r}")
        seen.add(package.name)
