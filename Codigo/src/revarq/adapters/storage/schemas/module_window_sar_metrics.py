"""Schema de ``metricas_modulo_janela``: SAR encolhido e fronteira por módulo e janela."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.shared import INTEGER, PRECISE_RATIO, RATIO, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.language import Language
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord

__all__ = ["MODULE_WINDOW_SAR_SCHEMA"]

MODULE_WINDOW_SAR_SCHEMA: Final = Schema(
    name="metricas_modulo_janela",
    folder="metricas",
    record_type=ModuleWindowSarRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("modulo", "module", TEXT),
        Column("janela", "window", INTEGER),
        Column("linguagem", "language", EnumCodec(Language)),
        Column("n_prs", "prs_count", INTEGER),
        Column("sar_medio", "mean_sar", PRECISE_RATIO, optional=True),
        Column("sar_encolhido", "shrunk_sar", PRECISE_RATIO, optional=True),
        Column("b", "boundary", INTEGER),
        Column("b_anterior", "previous_boundary", INTEGER, optional=True),
        Column("crescimento_relativo", "relative_growth", RATIO, optional=True),
        Column("crescimento_absoluto", "absolute_growth", INTEGER, optional=True),
        Column("crescimento_por_30_dias", "growth_per_30_days", RATIO, optional=True),
    ),
    key=("repo_id", "modulo", "janela"),
)
