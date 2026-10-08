from dataclasses import replace

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.size_band import SizeBand, size_band
from tests.fakes.diff_local_builders import diff_local_row, failed_diff_local_row


@pytest.mark.parametrize(
    ("lines", "band"),
    [
        (0, SizeBand.SMALL),
        (50, SizeBand.SMALL),
        (51, SizeBand.MEDIUM),
        (500, SizeBand.MEDIUM),
        (501, SizeBand.LARGE),
    ],
)
def test_the_size_band_follows_the_changed_lines(lines: int, band: SizeBand) -> None:
    assert size_band(lines) is band


def test_both_shapes_are_valid() -> None:
    assert diff_local_row().measures[4] == 1.0
    assert failed_diff_local_row().reason is not None


def test_an_ok_row_with_a_reason_or_a_missing_measure_is_refused() -> None:
    with pytest.raises(ContractViolation, match="no reason"):
        diff_local_row(reason="x")
    with pytest.raises(ContractViolation, match="every measure"):
        diff_local_row(agreement=None)


def test_a_failed_row_needs_a_reason_and_no_measure() -> None:
    with pytest.raises(ContractViolation, match="needs a reason"):
        failed_diff_local_row(reason=None)
    with pytest.raises(ContractViolation, match="no measures"):
        failed_diff_local_row(local_edges=1)


def test_the_edge_counts_must_be_coherent() -> None:
    with pytest.raises(ContractViolation, match="inconsistent"):
        diff_local_row(local_edges=2, full_edges=2, only_local=1, only_full=0)
    with pytest.raises(ContractViolation, match="inconsistent"):
        diff_local_row(local_edges=1, only_local=2, full_edges=3, only_full=0)


def test_a_partial_agreement_is_valid() -> None:
    row = diff_local_row(local_edges=3, full_edges=3, only_local=1, only_full=1, agreement=0.5)

    assert row.only_local == 1


def test_agreement_is_a_unit_interval_and_the_window_starts_at_one() -> None:
    with pytest.raises(ContractViolation, match="between 0 and 1"):
        diff_local_row(agreement=1.5)
    with pytest.raises(ContractViolation, match="fixed_window"):
        diff_local_row(fixed_window=0)


def test_a_negative_count_is_refused() -> None:
    with pytest.raises(ContractViolation):
        replace(diff_local_row(), outside_diff_edges=-1)
