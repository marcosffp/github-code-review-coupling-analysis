import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex


def test_parse_and_label_round_trip() -> None:
    index = ReleaseIndex.parse("R3")

    assert index.position == 3
    assert index.label == "R3"
    assert str(index) == "R3"


@pytest.mark.parametrize("raw", ["3", "W3", "R-1", "r3", "R"])
def test_parse_rejects_invalid_labels(raw: str) -> None:
    with pytest.raises(ContractViolation):
        ReleaseIndex.parse(raw)


def test_negative_position_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        ReleaseIndex(-1)


def test_indexes_are_ordered_by_position() -> None:
    assert sorted([ReleaseIndex(2), ReleaseIndex(0), ReleaseIndex(1)]) == [
        ReleaseIndex(0),
        ReleaseIndex(1),
        ReleaseIndex(2),
    ]


def test_previous_returns_prior_release() -> None:
    assert ReleaseIndex(4).previous() == ReleaseIndex(3)


def test_first_release_has_no_previous() -> None:
    with pytest.raises(ContractViolation):
        ReleaseIndex(0).previous()


@pytest.mark.parametrize("raw", ["R007", "R٣"])
def test_parse_rejects_non_canonical_labels(raw: str) -> None:
    with pytest.raises(ContractViolation):
        ReleaseIndex.parse(raw)
