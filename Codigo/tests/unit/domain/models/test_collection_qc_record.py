import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.collection_qc_record import CollectionQcRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.search_totals import SearchTotals

_REPO = RepoId("acme", "widgets")


def _record(  # noqa: PLR0913 - um campo de teste por coluna
    *,
    stored: int = 10,
    search_sum: int | None = 10,
    overlaps: int = 0,
    at_cap: int = 0,
    truncated: int = 0,
    anomalous: int = 0,
) -> CollectionQcRecord:
    return CollectionQcRecord(_REPO, stored, search_sum, overlaps, at_cap, truncated, anomalous)


def test_ok_when_storage_matches_the_searches_with_no_cap_and_no_truncation() -> None:
    record = _record()

    assert record.ok
    assert record.problems() == []


def test_the_border_overlaps_are_discounted_from_the_search_sum() -> None:
    assert _record(stored=10, search_sum=12, overlaps=2).ok


def test_not_ok_when_storage_differs_from_the_searches() -> None:
    record = _record(stored=9, search_sum=10)

    assert not record.ok
    assert record.problems() == ["storage has 9 pull request(s) but the searches found 10"]


def test_not_ok_with_a_search_at_the_cap() -> None:
    record = _record(at_cap=1)

    assert not record.ok
    assert record.problems() == ["1 search(es) reached the 1000 result cap"]


def test_not_ok_with_truncated_pull_requests() -> None:
    record = _record(truncated=2)

    assert not record.ok
    assert record.problems() == ["2 pull request(s) are marked truncated"]


def test_not_ok_when_the_collection_recorded_no_searches() -> None:
    record = _record(search_sum=None)

    assert not record.ok
    assert record.problems() == ["the collection did not record its searches"]


def test_anomalies_are_counted_but_do_not_change_ok_by_themselves() -> None:
    record = _record(anomalous=3)

    assert record.ok
    assert record.anomalous_prs == 3


def test_the_search_totals_become_a_record() -> None:
    totals = SearchTotals(issue_count_sum=12, edge_overlaps=2, searches_at_cap=0, anomalous_prs=1)

    record = CollectionQcRecord.from_totals(_REPO, stored_prs=10, truncated_prs=0, totals=totals)

    assert record == _record(stored=10, search_sum=12, overlaps=2, anomalous=1)


def test_no_totals_means_unknown_searches() -> None:
    record = CollectionQcRecord.from_totals(_REPO, stored_prs=10, truncated_prs=0, totals=None)

    assert record.search_sum is None


def test_the_stored_counts_can_be_refreshed_keeping_the_search_facts() -> None:
    old = _record(stored=10, search_sum=12, overlaps=2, anomalous=1)

    new = old.with_storage(stored_prs=11, truncated_prs=1)

    assert (new.stored_prs, new.truncated_prs) == (11, 1)
    assert (new.search_sum, new.edge_overlaps, new.anomalous_prs) == (12, 2, 1)


@pytest.mark.parametrize("field", ["stored", "overlaps", "at_cap", "truncated", "anomalous"])
def test_negative_counts_are_rejected(field: str) -> None:
    with pytest.raises(ContractViolation):
        _record(**{field: -1})


def test_a_negative_search_sum_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        _record(search_sum=-1)


def test_totals_reject_negative_counts() -> None:
    with pytest.raises(ContractViolation):
        SearchTotals(issue_count_sum=-1, edge_overlaps=0, searches_at_cap=0, anomalous_prs=0)
