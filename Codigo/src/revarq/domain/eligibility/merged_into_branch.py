"""Regra: o PR foi mergeado na branch principal."""

from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.pull_request import PullRequest

__all__ = ["MergedIntoBranch"]


class MergedIntoBranch:
    reason = "not_merged_into_default_branch"

    def __init__(self, branch: str) -> None:
        require_non_blank(branch, "branch")
        self._branch = branch

    def accepts(self, pr: PullRequest) -> bool:
        return (
            pr.is_merged
            and pr.base_branch == self._branch
            and pr.merge_commit_sha is not None
            and pr.parent_sha is not None
        )
