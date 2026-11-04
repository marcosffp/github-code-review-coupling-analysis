"""Regras que definem um módulo congelado (protocolo 6.1)."""

from enum import StrEnum

__all__ = ["ModuleRule"]


class ModuleRule(StrEnum):
    """Regra que originou o módulo; o valor é o texto gravado em ``modulos``."""

    PYTHON_SUBPACKAGE = "python_subpacote"
    PYTHON_CORE = "python_core"
    TS_WORKSPACE_PACKAGE = "ts_pacote_workspace"
    TS_SRC_DIRECTORY = "ts_diretorio_src"
    TS_SRC_CORE = "ts_src_core"
    TS_PROJECTS_DIRECTORY = "ts_diretorio_projects"

    @property
    def is_catch_all(self) -> bool:
        """Verdadeiro para o módulo ``core``, que fica com o que nenhum submódulo possui.

        É o único módulo cuja raiz pode conter a raiz de outro módulo: o dono continua único
        porque vence sempre a raiz mais específica.
        """
        return self in {ModuleRule.PYTHON_CORE, ModuleRule.TS_SRC_CORE}
