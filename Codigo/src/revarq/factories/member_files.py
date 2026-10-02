"""Leitores e escritores dos arquivos ``<schema>_<sufixo>.csv`` de um integrante."""

from dataclasses import dataclass

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.member import Member
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["MemberFiles"]


@dataclass(frozen=True, slots=True)
class MemberFiles:
    """Os arquivos de um integrante: o sufixo é ``P1`` a ``P6``."""

    backend: StorageBackend
    member: Member

    def reader[R](self, schema: Schema[R]) -> RecordReader[R]:
        return self.backend.reader(schema, self.member.value)

    def writer[R](self, schema: Schema[R]) -> RecordWriter[R]:
        return self.backend.writer(schema, self.member.value)
