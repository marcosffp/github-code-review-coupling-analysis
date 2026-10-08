"""Módulos congelados de TypeScript (protocolo 6.1): pacote de workspace ou pasta de ``src/``."""

from collections.abc import Collection
from pathlib import Path

from revarq.adapters.modules.ts_workspace_packages import workspace_packages
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.rules.module_census import without_empty_modules

__all__ = ["TsFrozenLayout"]

_SRC = "src"
_CORE = "core"
_MIN_DEPTH_IN_SRC = 3


class TsFrozenLayout:
    def build(self, root: Path, files: tuple[str, ...]) -> FrozenLayout:
        """Pacotes de workspace de primeiro nível; em pacote único, as pastas de primeiro nível
        de ``src/`` mais um ``core`` com os arquivos soltos de ``src/``.

        Nunca devolve o módulo único ``<root>`` do piloto: um repositório sem workspace nem
        ``src/`` fica sem módulos. Pacote aninhado em outro pertence ao pacote externo.
        """
        paths = _outermost([package.path for package in workspace_packages(root, files)])
        layout = _workspace_layout(paths) if paths else _src_layout(files)
        return without_empty_modules(layout, files)


def _outermost(paths: list[str]) -> list[str]:
    return [
        path
        for path in sorted(paths)
        if not any(path.startswith(f"{other}/") for other in paths if other != path)
    ]


def _workspace_layout(paths: list[str]) -> FrozenLayout:
    modules = tuple(FrozenModule(path, path, ModuleRule.TS_WORKSPACE_PACKAGE) for path in paths)
    return FrozenLayout(Language.TYPESCRIPT, tuple(paths), modules)


def _src_layout(files: Collection[str]) -> FrozenLayout:
    if not any(path.startswith(f"{_SRC}/") for path in files):
        return FrozenLayout(Language.TYPESCRIPT, (), ())
    modules = (
        FrozenModule(_CORE, _SRC, ModuleRule.TS_SRC_CORE),
        *(
            FrozenModule(f"{_SRC}/{folder}", f"{_SRC}/{folder}", ModuleRule.TS_SRC_DIRECTORY)
            for folder in sorted(_first_level_folders(files))
        ),
    )
    return FrozenLayout(Language.TYPESCRIPT, (_SRC,), modules)


def _first_level_folders(files: Collection[str]) -> set[str]:
    split = (path.split("/") for path in files if path.startswith(f"{_SRC}/"))
    return {parts[1] for parts in split if len(parts) >= _MIN_DEPTH_IN_SRC}
