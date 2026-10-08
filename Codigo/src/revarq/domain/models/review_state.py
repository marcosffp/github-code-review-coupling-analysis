"""Estado de um review (``PullRequestReviewState`` do GitHub)."""

from enum import StrEnum

__all__ = ["ReviewState"]


class ReviewState(StrEnum):
    APPROVED = "APPROVED"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    COMMENTED = "COMMENTED"
    DISMISSED = "DISMISSED"
    PENDING = "PENDING"
