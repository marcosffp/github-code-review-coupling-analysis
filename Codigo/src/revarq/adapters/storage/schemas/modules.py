"""Schemas de ``modulos_Pn`` e ``modulos_resumo_Pn`` (protocolo 6.1): o layout congelado."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, REPO_ID, SHA, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.module_summary_record import ModuleSummaryRecord

__all__ = ["MODULES_SCHEMA", "MODULE_SUMMARIES_SCHEMA"]

MODULES_SCHEMA: Final = Schema(
    name="modulos",
    folder="dados",
    record_type=ModuleRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("modulo", "module", TEXT),
        Column("raiz", "root", TEXT),
        Column("n_arquivos", "file_count", INTEGER),
        Column("regra", "rule", EnumCodec(ModuleRule)),
    ),
    key=("repo_id", "modulo"),
)

MODULE_SUMMARIES_SCHEMA: Final = Schema(
    name="modulos_resumo",
    folder="dados",
    record_type=ModuleSummaryRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("janela", "window", INTEGER),
        Column("sha", "sha", SHA),
        Column("n_modulos", "module_count", INTEGER),
        Column("n_arquivos_producao", "production_files", INTEGER),
        Column("n_arquivos_sem_dono", "unowned_files", INTEGER),
        Column("fracao_maior_modulo", "largest_share", RATIO, optional=True),
    ),
    key=("repo_id",),
)
