"""Situação de um repositório no processo de seleção."""

from enum import StrEnum

__all__ = ["RepositoryStatus"]


class RepositoryStatus(StrEnum):
    STARTER = "titular"
    RESERVE = "reserva"
    REJECTED = "rejeitado"
    EXTRACTOR_FAILURE = "falha_extrator"
