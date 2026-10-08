"""Schema de ``modulo_janela_Pn`` (protocolo 6.3): fronteira por módulo e janela."""

from typing import Final

from revarq.adapters.storage.codecs.shared import INTEGER, RATIO, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.module_window_record import ModuleWindowRecord

__all__ = ["MODULE_WINDOWS_SCHEMA"]

MODULE_WINDOWS_SCHEMA: Final = Schema(
    name="modulo_janela",
    folder="dados",
    record_type=ModuleWindowRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("modulo", "module", TEXT),
        Column("janela", "window", INTEGER),
        Column("n_arquivos", "file_count", INTEGER),
        Column("janela_anterior", "previous_window", INTEGER, optional=True),
        Column("b", "boundary", INTEGER),
        Column("b_anterior", "previous_boundary", INTEGER, optional=True),
        Column("crescimento_relativo", "relative_growth", RATIO, optional=True),
        Column("crescimento_absoluto", "absolute_growth", INTEGER, optional=True),
        Column("crescimento_por_30_dias", "growth_per_30_days", RATIO, optional=True),
        Column("n_prs_que_tocaram", "prs_touching", INTEGER),
        Column("n_prs_total_da_janela", "prs_in_window", INTEGER),
        Column("n_prs_ok_da_janela", "prs_ok_in_window", INTEGER),
    ),
    key=("repo_id", "modulo", "janela"),
)
