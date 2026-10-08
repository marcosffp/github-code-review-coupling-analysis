"""Linha de ``pr_arquivos_Pn`` (protocolo 7.3): um arquivo alterado por um PR."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_optional_non_blank,
)
from revarq.domain.models.repo_id import RepoId
from revarq.domain.rules.file_classification import ExclusionReason

__all__ = ["PullRequestFileRecord"]


@dataclass(frozen=True, slots=True)
class PullRequestFileRecord:
    """Arquivo do PR, com a classificação de produção (6.1) e o módulo dono.

    ``module`` só existe em arquivo de produção; ``exclusion_reason`` só existe em arquivo
    que não é de produção.
    """

    repo_id: RepoId
    pr_id: int
    path: str
    status: FileStatus | None
    previous_path: str | None
    additions: int
    deletions: int
    is_production: bool
    module: str | None
    exclusion_reason: ExclusionReason | None

    def __post_init__(self) -> None:
        require_non_negative(self.pr_id, "pr_id")
        require_non_blank(self.path, "path")
        require_optional_non_blank(self.previous_path, "previous_path")
        require_optional_non_blank(self.module, "module")
        require_non_negative(self.additions, "additions")
        require_non_negative(self.deletions, "deletions")
        if self.is_production != (self.exclusion_reason is None):
            raise ContractViolation(
                f"file {self.path!r}: a production file has no exclusion reason, and only it"
            )
        if self.module is not None and not self.is_production:
            raise ContractViolation(f"file {self.path!r}: only a production file has a module")
