from datetime import UTC, datetime

from revarq.application.selection.candidate_list import CandidateListBuilder, candidate_query
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.models.candidate_list_entry import CandidateListEntry, CandidateQuery
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords

_QUERY = candidate_query(50, None, FunnelV13Thresholds())


class _Search:
    def __init__(self, found: dict[Language, tuple[RepoId, ...]]) -> None:
        self._found = found
        self.queries: list[tuple[Language, CandidateQuery]] = []

    def candidates(self, language: Language, query: CandidateQuery) -> tuple[RepoId, ...]:
        self.queries.append((language, query))
        return self._found[language]


def _repo(name: str) -> RepoId:
    return RepoId("acme", name)


def _found() -> dict[Language, tuple[RepoId, ...]]:
    return {
        Language.TYPESCRIPT: (_repo("ts-a"), _repo("ts-b")),
        Language.PYTHON: (_repo("py-a"), _repo("old-py")),
    }


def test_query_uses_the_round_stars_and_the_t5_shortcut() -> None:
    assert _QUERY.min_stars == 50
    assert _QUERY.max_stars is None
    assert _QUERY.pushed_after == datetime(2023, 7, 1, tzinfo=UTC)
    assert _QUERY.created_before == datetime(2026, 10, 24, tzinfo=UTC)


def test_reserve_rounds_bound_the_stars_from_above() -> None:
    reserve = candidate_query(20, 49, FunnelV13Thresholds())
    assert (reserve.min_stars, reserve.max_stars) == (20, 49)


def test_builds_saves_and_drops_the_repositories_used_before() -> None:
    search = _Search(_found())
    store: InMemoryRecords[CandidateListEntry] = InMemoryRecords()
    builder = CandidateListBuilder(search, {_repo("old-py")}, FakeRunLogger())

    built = builder.build(_QUERY, store, store)

    assert built[Language.PYTHON] == (_repo("py-a"),)
    assert built[Language.TYPESCRIPT] == (_repo("ts-a"), _repo("ts-b"))
    assert [entry.repo_id for entry in store.read_all()] == [
        _repo("ts-a"),
        _repo("ts-b"),
        _repo("py-a"),
    ]
    assert [language for language, _ in search.queries] == list(Language)


def test_a_saved_list_is_reused_without_asking_the_api_again() -> None:
    store: InMemoryRecords[CandidateListEntry] = InMemoryRecords()
    CandidateListBuilder(_Search(_found()), set(), FakeRunLogger()).build(_QUERY, store, store)
    again = _Search({Language.TYPESCRIPT: (), Language.PYTHON: ()})

    built = CandidateListBuilder(again, set(), FakeRunLogger()).build(_QUERY, store, store)

    assert again.queries == []
    assert built[Language.PYTHON] == (_repo("py-a"), _repo("old-py"))


def test_exclusions_are_applied_to_a_saved_list() -> None:
    store: InMemoryRecords[CandidateListEntry] = InMemoryRecords()
    CandidateListBuilder(_Search(_found()), set(), FakeRunLogger()).build(_QUERY, store, store)

    built = CandidateListBuilder(
        _Search({Language.TYPESCRIPT: (), Language.PYTHON: ()}),
        {_repo("old-py")},
        FakeRunLogger(),
    ).build(_QUERY, store, store)

    assert built[Language.PYTHON] == (_repo("py-a"),)
