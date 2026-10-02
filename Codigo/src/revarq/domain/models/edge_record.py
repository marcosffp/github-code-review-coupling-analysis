"""Linha de ``arestas_Pn.csv``: dependência entre dois arquivos de produção."""

from dataclasses import dataclass

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["EdgeRecord"]


@dataclass(frozen=True, slots=True)
class EdgeRecord:
    repo_id: RepoId
    commit_sha: Sha
    source_file: str
    target_file: str
    extractor: str
