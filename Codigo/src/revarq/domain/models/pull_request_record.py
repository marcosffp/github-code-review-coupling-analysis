"""Linha de ``pr_dados_Pn.csv``."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_optional_non_blank,
)
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.merge_method import MergeMethod

__all__ = ["GHOST_LOGIN", "PullRequestRecord"]

GHOST_LOGIN = "ghost"


@dataclass(frozen=True, slots=True)
class PullRequestRecord:
    repo_id: RepoId
    pr_id: int
    member: Member
    window: WindowIndex | None
    created_at: datetime
    merged_at: datetime
    merge_commit_sha: Sha
    parent_sha: Sha
    author_login: str
    author_is_bot: bool
    author_is_ai_agent: bool
    reviewer_count: int
    had_human_review: bool
    comment_count: int
    iteration_count: int
    merge_time_hours: float
    changed_files: int
    production_files: int
    discussed_files: int
    changed_lines: int
    pr_type: PullRequestType
    touched_modules: tuple[str, ...]
    touched_module_count: int
    total_modules: int
    in_delta_sample: bool
    title: str
    labels: tuple[str, ...]
    author_association: str | None
    ready_for_review_at: datetime | None
    first_review_at: datetime | None
    merged_by: str | None
    merge_parents: tuple[Sha, ...]
    merge_method: MergeMethod
    base_ref: str
    additions: int | None
    deletions: int | None
    total_changed_files: int | None
    commit_count: int | None
    truncated: bool
    stacked: bool
    large: bool
    merge_subject_pr_number: int | None
    creates_or_removes_module: bool | None
    fixed_window: int | None = None

    def __post_init__(self) -> None:
        require_aware(self.created_at, "created_at")
        require_aware(self.merged_at, "merged_at")
        require_non_blank(self.author_login, "author_login")
        require_non_blank(self.base_ref, "base_ref")
        self._require_valid_detail_fields()
        self._require_valid_fixed_window()
        self._require_non_negative_fields()
        self._require_merge_after_creation()
        self._require_files_nested()
        self._require_consistent_module_count()
        self._require_touched_within_total()

    def _require_valid_detail_fields(self) -> None:
        for name in ("ready_for_review_at", "first_review_at"):
            moment = getattr(self, name)
            if moment is not None:
                require_aware(moment, name)
        require_optional_non_blank(self.author_association, "author_association")
        require_optional_non_blank(self.merged_by, "merged_by")
        for name in (
            "additions",
            "deletions",
            "total_changed_files",
            "commit_count",
            "merge_subject_pr_number",
        ):
            value = getattr(self, name)
            if value is not None:
                require_non_negative(value, name)

    def _require_valid_fixed_window(self) -> None:
        if self.fixed_window is not None and (
            isinstance(self.fixed_window, bool) or self.fixed_window < 1
        ):
            raise ContractViolation(f"PR {self.pr_id}: fixed_window must be >= 1")

    def _require_non_negative_fields(self) -> None:
        numeric_fields = {
            "pr_id": self.pr_id,
            "reviewer_count": self.reviewer_count,
            "comment_count": self.comment_count,
            "iteration_count": self.iteration_count,
            "merge_time_hours": self.merge_time_hours,
            "changed_files": self.changed_files,
            "production_files": self.production_files,
            "discussed_files": self.discussed_files,
            "changed_lines": self.changed_lines,
            "total_modules": self.total_modules,
        }
        for name, value in numeric_fields.items():
            require_non_negative(value, name)

    def _require_merge_after_creation(self) -> None:
        if self.merged_at < self.created_at:
            raise ContractViolation(f"PR {self.pr_id}: merged_at is before created_at")

    def _require_files_nested(self) -> None:
        if self.production_files > self.changed_files:
            raise ContractViolation(f"PR {self.pr_id}: production_files exceeds changed_files")
        if self.discussed_files > self.production_files:
            raise ContractViolation(f"PR {self.pr_id}: discussed_files exceeds production_files")

    def _require_consistent_module_count(self) -> None:
        if self.touched_module_count != len(self.touched_modules):
            raise ContractViolation(
                f"PR {self.pr_id}: touched_module_count differs from touched_modules"
            )

    def _require_touched_within_total(self) -> None:
        if self.touched_module_count > self.total_modules:
            raise ContractViolation(f"PR {self.pr_id}: touched_module_count exceeds total_modules")
