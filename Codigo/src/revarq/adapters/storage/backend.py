"""Backend de storage: fábrica de leitores e escritores por schema."""

from collections.abc import Sequence
from typing import Any, Protocol

from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.unit_write import UnitWrite
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["StorageBackend"]


class StorageBackend(Protocol):
    def reader[R](self, schema: Schema[R], suffix: str) -> RecordReader[R]: ...

    def writer[R](self, schema: Schema[R], suffix: str) -> RecordWriter[R]: ...

    def write_unit(self, suffix: str, writes: Sequence[UnitWrite[Any]]) -> None:
        """Aplica ``writes`` aos arquivos do ``suffix``, na ordem, como uma unidade.

        Cada gravação troca as linhas do seu escopo numa tabela (veja ``UnitWrite``). A garantia
        depende do backend, e quem chama deve pôr por último a gravação que "marca" a unidade
        como completa (a linha do PR):

        - SQLite: tudo numa transação; ou todas as gravações aparecem, ou nenhuma.
        - CSV: uma gravação atômica por arquivo, na ordem dada; se uma falhar, as anteriores
          ficam gravadas e as seguintes não. Como a marca vai por último, uma unidade com a
          marca está sempre completa, e uma sem a marca é refeita.

        Seguro para várias threads: as unidades de um mesmo backend são serializadas.
        """
        ...
