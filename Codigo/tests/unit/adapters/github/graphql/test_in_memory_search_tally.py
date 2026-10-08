from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.search_totals import SearchTotals
from tests.fakes.threads import run_in_threads

_A = RepoId("acme", "a")
_B = RepoId("acme", "b")


def test_a_repository_without_a_collection_has_no_totals() -> None:
    assert InMemorySearchTally().totals(_A) is None


def test_begin_creates_zeroed_totals() -> None:
    tally = InMemorySearchTally()

    tally.begin(_A)

    assert tally.totals(_A) == SearchTotals(0, 0, 0, 0)


def test_searches_overlaps_and_anomalies_are_accumulated_per_repository() -> None:
    tally = InMemorySearchTally()
    tally.begin(_A)
    tally.begin(_B)

    tally.record_search(_A, 5, at_cap=False)
    tally.record_search(_A, 1000, at_cap=True)
    tally.record_edge_overlap(_A)
    tally.record_anomaly(_A)
    tally.record_anomaly(_A)
    tally.record_search(_B, 7, at_cap=False)

    assert tally.totals(_A) == SearchTotals(1005, 1, 1, 2)
    assert tally.totals(_B) == SearchTotals(7, 0, 0, 0)


def test_begin_discards_what_a_previous_collection_recorded() -> None:
    tally = InMemorySearchTally()
    tally.begin(_A)
    tally.record_search(_A, 9, at_cap=False)

    tally.begin(_A)

    assert tally.totals(_A) == SearchTotals(0, 0, 0, 0)


def test_recording_without_begin_starts_the_repository() -> None:
    tally = InMemorySearchTally()

    tally.record_search(_A, 3, at_cap=False)

    assert tally.totals(_A) == SearchTotals(3, 0, 0, 0)


def test_concurrent_recording_loses_nothing() -> None:
    tally = InMemorySearchTally()
    tally.begin(_A)

    def record(_index: int) -> None:
        for _ in range(500):
            tally.record_search(_A, 1, at_cap=False)

    run_in_threads(8, record)

    assert tally.totals(_A) == SearchTotals(4000, 0, 0, 0)
