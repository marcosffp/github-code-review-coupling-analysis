from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.sha import Sha
from revarq.domain.models.tag import Tag

_SHA = Sha("a" * 40)


def test_creates_valid_tag() -> None:
    tag = Tag("v1.0.0", _SHA, datetime(2024, 1, 1, tzinfo=UTC))

    assert tag.name == "v1.0.0"


@pytest.mark.parametrize("name", ["", "  "])
def test_rejects_blank_name(name: str) -> None:
    with pytest.raises(ContractViolation):
        Tag(name, _SHA, datetime(2024, 1, 1, tzinfo=UTC))


def test_rejects_naive_committed_at() -> None:
    with pytest.raises(ContractViolation):
        Tag("v1", _SHA, datetime(2024, 1, 1))  # noqa: DTZ001
