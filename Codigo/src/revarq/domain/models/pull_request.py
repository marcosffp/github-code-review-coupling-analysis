"""Agregado com tudo o que o pipeline usa de um PR."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["PullRequest"]

_COLLECTION_FIELDS = (
    "labels",
    "reviews",
    "review_comments",
    "conversation_comments",
    "commits",
    "files",
)


@dataclass(frozen=True, slots=True)
class PullRequest:
    number: int
    title: str
    author: Account | None
    created_at: datetime
    merged_at: datetime | None
    base_branch: str
    merge_commit_sha: Sha | None
    parent_sha: Sha | None
    labels: tuple[str, ...] = ()
    reviews: tuple[Review, ...] = ()
    review_comments: tuple[ReviewComment, ...] = ()
    conversation_comments: tuple[ConversationComment, ...] = ()
    commits: tuple[PullRequestCommit, ...] = ()
    files: tuple[ChangedFile, ...] = ()

    def __post_init__(self) -> None:
        self._freeze_collections()
        require_non_blank(self.base_branch, "base_branch")
        if self.number < 1:
            raise ContractViolation(f"PR number must be at least 1, got {self.number}")
        require_aware(self.created_at, "created_at")
        if self.merged_at is not None:
            self._require_valid_merge(self.merged_at)

    @property
    def is_merged(self) -> bool:
        return self.merged_at is not None

    def _freeze_collections(self) -> None:
        for name in _COLLECTION_FIELDS:
            object.__setattr__(self, name, tuple(getattr(self, name)))

    def _require_valid_merge(self, merged_at: datetime) -> None:
        require_aware(merged_at, "merged_at")
        if merged_at < self.created_at:
            raise ContractViolation(f"PR {self.number}: merged_at is before created_at")
