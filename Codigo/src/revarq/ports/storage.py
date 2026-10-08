"""Porta de persistência de registros (o "onde salvar" do pipeline)."""

from collections.abc import Callable, Iterable
from typing import Protocol

__all__ = ["RecordAppender", "RecordReader", "RecordUpserter", "RecordWriter"]


class RecordReader[R](Protocol):
    def read_all(self) -> list[R]:
        """Devolve todos os registros gravados (lista vazia se não houver nenhum)."""
        ...


class RecordWriter[R](Protocol):
    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        """Remove os registros em que ``predicate`` é verdadeiro e grava ``records``.

        A operação é atômica.
        """
        ...

    def overwrite(self, records: Iterable[R]) -> None:
        """Substitui todo o conteúdo por ``records``, atomicamente."""
        ...


class RecordAppender[R](Protocol):
    """Extensão opcional do escritor: acrescentar sem reescrever (achada com ``getattr``)."""

    def append(self, records: Iterable[R]) -> None:
        """Acrescenta ``records`` em custo constante; para a mesma chave, o último vale."""
        ...


class RecordUpserter[R](Protocol):
    """Extensão opcional do escritor: substituir por chave natural (achada com ``getattr``)."""

    def upsert(self, records: Iterable[R]) -> None:
        """Insere ``records`` ou substitui o registro de mesma chave, atomicamente."""
        ...
