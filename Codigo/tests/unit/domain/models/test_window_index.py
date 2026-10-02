import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.window_index import WindowIndex


def test_parse_and_label_round_trip() -> None:
    window = WindowIndex.parse("W2")

    assert window.number == 2
    assert window.label == "W2"
    assert str(window) == "W2"


@pytest.mark.parametrize("raw", ["W0", "R1", "2", "w2"])
def test_parse_rejects_invalid_labels(raw: str) -> None:
    with pytest.raises(ContractViolation):
        WindowIndex.parse(raw)


def test_window_is_bounded_by_previous_and_closing_release() -> None:
    window = WindowIndex(3)

    assert window.opening_release == ReleaseIndex(2)
    assert window.closing_release == ReleaseIndex(3)


def test_closing_at_maps_release_to_its_window() -> None:
    assert WindowIndex.closing_at(ReleaseIndex(5)) == WindowIndex(5)


def test_first_release_closes_no_window() -> None:
    with pytest.raises(ContractViolation):
        WindowIndex.closing_at(ReleaseIndex(0))


@pytest.mark.parametrize("raw", ["W01", "W٣"])
def test_parse_rejects_non_canonical_labels(raw: str) -> None:
    with pytest.raises(ContractViolation):
        WindowIndex.parse(raw)
