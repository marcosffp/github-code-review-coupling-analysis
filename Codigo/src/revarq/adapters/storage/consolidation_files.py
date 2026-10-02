"""Monta o ``ConsolidationFile`` de um schema a partir do backend de storage."""

from typing import Final

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.ports.consolidation_file import ConsolidationFile
from revarq.ports.storage import RecordReader

__all__ = ["consolidation_file"]

_REPO_COLUMN: Final = "repo_id"


def consolidation_file[R](
    backend: StorageBackend, schema: Schema[R], target_suffix: str
) -> ConsolidationFile[R]:
    """Lê ``<schema>_Pn`` de cada integrante e grava ``<schema>_<target_suffix>``.

    A chave e o repositório de cada registro vêm do schema.
    """

    def read_member(member: Member) -> RecordReader[R]:
        return backend.reader(schema, member.value)

    def key_of(record: R) -> tuple[str, ...]:
        return schema.key_of(schema.encode(record))

    def repo_of(record: R) -> RepoId:
        return RepoId.parse(schema.encode(record)[_REPO_COLUMN])

    return ConsolidationFile(
        schema.name, read_member, key_of, repo_of, backend.writer(schema, target_suffix)
    )
