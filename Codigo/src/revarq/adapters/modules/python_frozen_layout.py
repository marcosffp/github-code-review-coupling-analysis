"""Módulos congelados de Python (protocolo 6.1): subpacote de primeiro nível ou ``core``."""

from pathlib import Path

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.rules.module_census import without_empty_modules
from revarq.domain.rules.python_root_packages import (
    PythonPackage,
    direct_subpackages,
    python_root_packages,
)

__all__ = ["PythonFrozenLayout"]

_CORE = "core"


class PythonFrozenLayout:
    def build(self, root: Path, files: tuple[str, ...]) -> FrozenLayout:
        """Por pacote raiz: um módulo por subpacote direto e um ``core`` com o resto.

        Com um único pacote raiz o módulo dos arquivos soltos chama-se ``core``; com vários, cada
        pacote nomeia o seu pelo próprio pacote (``alpha``, ``beta``), que nunca colide com um
        subpacote (``alpha.sub``). A profundidade é sempre 1: um subpacote aninhado pertence ao
        subpacote de primeiro nível.
        """
        del root
        packages = _root_packages(files)
        modules = [
            module
            for package in packages
            for module in _package_modules(package, files, single=len(packages) == 1)
        ]
        scope = tuple(package.path for package in packages)
        return without_empty_modules(FrozenLayout(Language.PYTHON, scope, tuple(modules)), files)


def _root_packages(files: tuple[str, ...]) -> tuple[PythonPackage, ...]:
    try:
        return python_root_packages(files)
    except ContractViolation as error:
        raise PermanentError(f"invalid Python root packages in repository: {error}") from error


def _package_modules(
    package: PythonPackage, files: tuple[str, ...], *, single: bool
) -> list[FrozenModule]:
    core_name = _CORE if single else package.name
    core = FrozenModule(core_name, package.path, ModuleRule.PYTHON_CORE)
    subpackages = [
        FrozenModule(sub.name, sub.path, ModuleRule.PYTHON_SUBPACKAGE)
        for sub in direct_subpackages(package, files)
    ]
    return [core, *subpackages]
