"""Descrição de um schema do contrato para a consolidação dos integrantes."""

from collections.abc import Callable
from dataclasses import dataclass

from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["ConsolidationFile"]


@dataclass(frozen=True, slots=True)
class ConsolidationFile[R]:
    """De onde ler cada integrante, a chave, o repositório de cada registro e onde gravar."""

    name: str
    read_member: Callable[[Member], RecordReader[R]]
    key_of: Callable[[R], tuple[str, ...]]
    repo_of: Callable[[R], RepoId]
    target: RecordWriter[R]
