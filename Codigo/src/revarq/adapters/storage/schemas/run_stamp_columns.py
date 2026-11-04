"""Colunas do carimbo de execução, iguais em todo arquivo que o funil grava."""

from typing import Any, Final

from revarq.adapters.storage.codecs.shared import FLAG, TEXT
from revarq.adapters.storage.column import Column

__all__ = ["RUN_STAMP_COLUMNS", "RUN_STAMP_COLUMNS_WITHOUT_RUN_ID"]

RUN_STAMP_COLUMNS_WITHOUT_RUN_ID: Final[tuple[Column[Any], ...]] = (
    Column("execucao_id", "execution_id", TEXT),
    Column("commit_revarq", "commit_revarq", TEXT),
    Column("arvore_limpa", "tree_clean", FLAG),
    Column("hash_config", "config_hash", TEXT),
)

RUN_STAMP_COLUMNS: Final[tuple[Column[Any], ...]] = (
    Column("run_id", "run_id", TEXT),
    *RUN_STAMP_COLUMNS_WITHOUT_RUN_ID,
)
