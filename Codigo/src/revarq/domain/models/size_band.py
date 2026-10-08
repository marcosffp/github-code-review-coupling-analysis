"""Faixa de tamanho de um PR, o segundo eixo da estratificação do gate (protocolo 7.9)."""

from enum import StrEnum
from typing import Final

__all__ = ["MEDIUM_MAX_LINES", "SMALL_MAX_LINES", "SizeBand", "size_band"]

SMALL_MAX_LINES: Final = 50
MEDIUM_MAX_LINES: Final = 500


class SizeBand(StrEnum):
    """O valor é o texto gravado em ``faixa_tamanho``.

    Os cortes (50 e 500 linhas alteradas) são uma escolha desta implementação: o protocolo pede
    "faixa de tamanho" sem fixar os limites.
    """

    SMALL = "pequeno"
    MEDIUM = "medio"
    LARGE = "grande"


def size_band(changed_lines: int) -> SizeBand:
    """Faixa pelas linhas alteradas (``pr_dados.linhas_alteradas``)."""
    if changed_lines <= SMALL_MAX_LINES:
        return SizeBand.SMALL
    if changed_lines <= MEDIUM_MAX_LINES:
        return SizeBand.MEDIUM
    return SizeBand.LARGE
