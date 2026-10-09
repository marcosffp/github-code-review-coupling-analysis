"""Entrada do piloto estrutural de um candidato: o que clonar e quais PRs conferir."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["PilotPullRequest", "StructureProbe"]


@dataclass(frozen=True, slots=True)
class PilotPullRequest:
    """PR do piloto: pai, commit de merge e a lista de arquivos que a API informou.

    ``listed_paths`` traz o caminho novo e, nas renomeações, também o antigo, como o
    ``git diff --name-only`` sem detecção de renomeação.
    """

    parent: Sha
    merge: Sha
    listed_paths: frozenset[str]


@dataclass(frozen=True, slots=True)
class StructureProbe:
    """Um candidato aceito pelo funil: primeiro e último snapshot e os PRs do piloto.

    Quem monta a sonda escolhe os ``pull_requests`` (20 no protocolo) de forma reprodutível.
    """

    repo: RepoId
    language: Language
    first_sha: Sha
    last_sha: Sha
    pull_requests: tuple[PilotPullRequest, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "pull_requests", tuple(self.pull_requests))
        if not self.pull_requests:
            raise ContractViolation(f"{self.repo.value}: the pilot needs at least one pull request")
