"""Schema de ``diff_local_Pn`` (protocolo 7.9, G5 e G6): o gate da extração local ao diff."""

from typing import Final

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.adapters.storage.codecs.language_codec import LanguageCodec
from revarq.adapters.storage.codecs.shared import FLAG, INTEGER, RATIO, REPO_ID, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.diff_local_record import DiffLocalRecord, DiffLocalStatus
from revarq.domain.models.size_band import SizeBand
from revarq.domain.rules.merge_method import MergeMethod

__all__ = ["DIFF_LOCAL_SCHEMA"]

DIFF_LOCAL_SCHEMA: Final = Schema(
    name="diff_local",
    folder="validacao",
    record_type=DiffLocalRecord,
    columns=(
        Column("repo_id", "repo_id", REPO_ID),
        Column("pr_id", "pr_id", INTEGER),
        Column("linguagem", "language", LanguageCodec()),
        Column("janela_fixa", "fixed_window", INTEGER),
        Column("faixa_tamanho", "size_band", EnumCodec(SizeBand)),
        Column("metodo_de_merge", "merge_method", EnumCodec(MergeMethod)),
        Column("status", "status", EnumCodec(DiffLocalStatus)),
        Column("motivo", "reason", TEXT, optional=True),
        Column("arestas_locais", "local_edges", INTEGER, optional=True),
        Column("arestas_completas", "full_edges", INTEGER, optional=True),
        Column("so_local", "only_local", INTEGER, optional=True),
        Column("so_completa", "only_full", INTEGER, optional=True),
        Column("concordancia", "agreement", RATIO, optional=True),
        Column("churn_local", "local_churn", INTEGER, optional=True),
        Column("churn_completo", "full_churn", INTEGER, optional=True),
        Column("aresta_fora_do_diff", "outside_diff_edges", INTEGER, optional=True),
        Column("arquivos_diff", "diff_files", INTEGER, optional=True),
        Column("arquivos_pr", "pr_files", INTEGER, optional=True),
        Column("lista_confere", "file_list_matches", FLAG, optional=True),
    ),
    key=("repo_id", "pr_id"),
)
