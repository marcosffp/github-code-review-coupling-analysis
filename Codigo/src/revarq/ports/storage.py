"""Porta de persistência de registros (o "onde salvar" do pipeline)."""

from collections.abc import Callable, Iterable
from typing import Protocol

__all__ = ["RecordReader", "RecordWriter"]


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
