"""Resultado do cálculo das respostas de acoplamento de um PR."""

from enum import StrEnum

__all__ = ["PrEdgeStatus"]


class PrEdgeStatus(StrEnum):
    """O valor é o texto gravado em ``pr_arestas``."""

    OK = "ok"
    FAILURE = "falha"
    NO_PRODUCTION_FILES = "sem_arquivos_de_producao"
