"""Detecção de módulos TypeScript por workspace (D2 TypeScript)."""

from pathlib import Path

from revarq.adapters.modules.layout_building import build_layout
from revarq.adapters.modules.ts_workspace_packages import workspace_packages
from revarq.domain.models.module_layout import ModuleLayout

__all__ = ["TsWorkspaceLayout"]

_REPOSITORY_ROOT = "."
_REPOSITORY_MODULE = "<root>"


class TsWorkspaceLayout:
    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        """Um módulo por pacote do workspace; sem workspace, um único módulo ``<root>``."""
        packages = workspace_packages(root, files)
        if not packages:
            return build_layout({_REPOSITORY_ROOT: _REPOSITORY_MODULE})
        return build_layout({package.path: package.path for package in packages})
