"""Linha de ``modulos_Pn``: um módulo do layout congelado de um repositório."""

from dataclasses import dataclass

from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_relative_path,
)
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.repo_id import RepoId

__all__ = ["ModuleRecord"]


@dataclass(frozen=True, slots=True)
class ModuleRecord:
    """Módulo, a pasta raiz, os arquivos de produção do último snapshot e a regra de origem."""

    repo_id: RepoId
    module: str
    root: str
    file_count: int
    rule: ModuleRule

    def __post_init__(self) -> None:
        require_non_blank(self.module, "module")
        require_relative_path(self.root, "root")
        require_non_negative(self.file_count, "file_count")
