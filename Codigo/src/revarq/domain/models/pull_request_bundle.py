"""Um PR e todas as suas linhas filhas, gravados juntos."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from revarq.domain.errors import ContractViolation
from revarq.domain.models.conversation_comment_record import ConversationCommentRecord
from revarq.domain.models.inline_comment_record import InlineCommentRecord
from revarq.domain.models.pull_request_commit_record import PullRequestCommitRecord
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review_record import ReviewRecord

__all__ = ["PullRequestBundle"]


class _Child(Protocol):
    @property
    def repo_id(self) -> RepoId: ...

    @property
    def pr_id(self) -> int: ...


@dataclass(frozen=True, slots=True)
class PullRequestBundle:
    """A linha de ``pr_dados`` e as linhas de arquivos, reviews, comentários e commits.

    Toda linha filha tem o ``repo_id`` e o ``pr_id`` da linha do PR.
    """

    pull_request: PullRequestRecord
    files: tuple[PullRequestFileRecord, ...]
    reviews: tuple[ReviewRecord, ...]
    inline_comments: tuple[InlineCommentRecord, ...]
    conversation_comments: tuple[ConversationCommentRecord, ...]
    commits: tuple[PullRequestCommitRecord, ...]

    def __post_init__(self) -> None:
        self._require_children_of_this_pull_request(
            [
                *self.files,
                *self.reviews,
                *self.inline_comments,
                *self.conversation_comments,
                *self.commits,
            ]
        )

    def _require_children_of_this_pull_request(self, children: Iterable[_Child]) -> None:
        repo = self.pull_request.repo_id
        number = self.pull_request.pr_id
        for child in children:
            if child.repo_id != repo:
                raise ContractViolation(f"PR {number}: a child row belongs to another repo_id")
            if child.pr_id != number:
                raise ContractViolation(f"PR {number}: a child row belongs to another pr_id")
