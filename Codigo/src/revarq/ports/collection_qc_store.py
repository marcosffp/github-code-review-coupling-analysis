"""Porta de gravação do controle de qualidade da coleta (``logs/qc_coleta_Pn.csv``)."""

from typing import Protocol

from revarq.domain.models.collection_qc_record import CollectionQcRecord

__all__ = ["CollectionQcStore"]


class CollectionQcStore(Protocol):
    def save(self, record: CollectionQcRecord) -> None:
        """Grava (ou troca) a linha do repositório; as demais linhas ficam como estão."""
        ...

    def read_all(self) -> list[CollectionQcRecord]:
        """Todas as linhas, em ordem de repositório; arquivo ausente é lista vazia."""
        ...
