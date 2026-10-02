from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account
from revarq.domain.models.review import Review

_AT = datetime(2024, 1, 2, tzinfo=UTC)


def test_rejects_naive_submitted_at() -> None:
    with pytest.raises(ContractViolation):
        Review(Account("bob"), datetime(2024, 1, 2))  # noqa: DTZ001


@pytest.mark.parametrize(("body", "expected"), [("", False), ("  ", False), ("ok", True)])
def test_has_text(body: str, expected: bool) -> None:
    assert Review(Account("bob"), _AT, body).has_text is expected


def test_accepts_deleted_author() -> None:
    assert Review(None, _AT).author is None
