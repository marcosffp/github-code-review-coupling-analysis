"""Detecção de módulos por pacotes Python (D2 Python)."""

from collections.abc import Collection
from pathlib import Path

from revarq.adapters.modules.layout_building import build_layout
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.rules.python_root_packages import (
    PythonPackage,
    direct_subpackages,
    python_root_packages,
)

__all__ = ["PythonPackageLayout"]


class PythonPackageLayout:
    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        """Pacote raiz único: ele e seus subpacotes diretos; vários: um módulo cada."""
        del root
        packages = _root_packages(files)
        if len(packages) == 1:
            packages = (packages[0], *direct_subpackages(packages[0], files))
        return build_layout(_roots(packages))


def _root_packages(files: Collection[str]) -> tuple[PythonPackage, ...]:
    try:
        return python_root_packages(files)
    except ContractViolation as error:
        raise PermanentError(f"invalid Python root packages in repository: {error}") from error


def _roots(packages: tuple[PythonPackage, ...]) -> dict[str, str]:
    return {package.path: package.name for package in packages}
