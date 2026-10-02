from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account
from revarq.domain.models.review_comment import ReviewComment

_AT = datetime(2024, 1, 2, tzinfo=UTC)


def test_creates_valid_comment() -> None:
    comment = ReviewComment(Account("bob"), "src/a.py", _AT)

    assert comment.path == "src/a.py"


@pytest.mark.parametrize("path", ["", "  "])
def test_rejects_blank_path(path: str) -> None:
    with pytest.raises(ContractViolation):
        ReviewComment(Account("bob"), path, _AT)


def test_rejects_naive_created_at() -> None:
    with pytest.raises(ContractViolation):
        ReviewComment(Account("bob"), "a.py", datetime(2024, 1, 2))  # noqa: DTZ001
