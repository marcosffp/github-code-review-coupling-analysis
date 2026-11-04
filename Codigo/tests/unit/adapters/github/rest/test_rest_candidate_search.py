from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

from revarq.adapters.github.http.http_types import HttpResponse
from revarq.adapters.github.rest.rest_candidate_search import RestCandidateSearch, _base_query
from revarq.adapters.github.rest.rest_client import RestClient
from revarq.domain.models.candidate_list_entry import CandidateQuery
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_http_client import FakeHttpClient, json_response
from tests.fakes.fake_run_logger import FakeRunLogger

_BASE = "https://api.github.com"
_QUERY = CandidateQuery(
    min_stars=100,
    created_before=datetime(2023, 1, 1, tzinfo=UTC),
    pushed_after=datetime(2025, 7, 1, tzinfo=UTC),
)
_NEXT = {"link": '<https://api.github.com/search/repositories?page=2>; rel="next"'}


def _count(total: int) -> HttpResponse:
    return json_response({"total_count": total, "items": []})


def _page(names: list[str], has_next: bool = False) -> HttpResponse:
    items: list[object] = [{"full_name": name} for name in names]
    return json_response(
        {"total_count": len(names), "items": items}, headers=_NEXT if has_next else None
    )


def _search(responses: list[HttpResponse]) -> tuple[tuple[RepoId, ...], FakeHttpClient]:
    fake = FakeHttpClient(responses)
    search = RestCandidateSearch(RestClient(fake, _BASE), FakeRunLogger())
    return search.candidates(Language.PYTHON, _QUERY), fake


def _params(fake: FakeHttpClient, index: int) -> dict[str, str]:
    query = parse_qs(urlsplit(fake.requests[index].url).query)
    return {key: value[0] for key, value in query.items()}


def test_a_small_universe_is_one_band_and_carries_the_filters() -> None:
    found, fake = _search([_count(2), _page(["acme/b", "acme/a"])])

    assert found == (RepoId("acme", "a"), RepoId("acme", "b"))  # ordem por identificador
    probe = _params(fake, 0)
    assert probe["per_page"] == "1"
    listing = _params(fake, 1)
    assert listing["q"] == (
        "language:Python stars:>=100 fork:false pushed:>=2025-07-01T00:00:00Z "
        "created:2008-01-01T00:00:00Z..2023-01-01T00:00:00Z"
    )
    assert listing["per_page"] == "100"
    assert fake.requests[1].scope == "candidates-python"


def test_a_band_above_the_cap_is_split_in_two_by_creation_date() -> None:
    responses = [
        _count(1500),  # tudo
        _count(900),  # primeira metade
        _count(600),  # segunda metade
        _page(["acme/old"]),
        _page(["acme/new", "acme/old"]),  # a repetição na borda é descartada
    ]

    found, fake = _search(responses)

    assert found == (RepoId("acme", "new"), RepoId("acme", "old"))
    first = _params(fake, 3)["q"]
    second = _params(fake, 4)["q"]
    boundary = first.split("..")[1]
    assert second.endswith(f"created:{boundary}..2023-01-01T00:00:00Z")


def test_every_page_of_a_band_is_read_up_to_the_cap() -> None:
    found, fake = _search([_count(150), _page(["acme/a"], True), _page(["acme/b"])])

    assert found == (RepoId("acme", "a"), RepoId("acme", "b"))
    assert len(fake.requests) == 3


def test_a_reserve_round_bounds_the_stars_and_never_filters_archived() -> None:
    query = CandidateQuery(
        min_stars=20,
        max_stars=49,
        created_before=datetime(2026, 10, 24, tzinfo=UTC),
        pushed_after=datetime(2023, 7, 1, tzinfo=UTC),
    )

    text = _base_query(Language.PYTHON, query)

    assert "stars:20..49" in text
    assert "archived" not in text


def test_a_parallel_map_gives_the_same_list_as_the_serial_search() -> None:
    class Recording:
        def __init__(self) -> None:
            self.batches: list[int] = []

        def __call__[T, R](self, function: Callable[[T], R], items: Sequence[T]) -> list[R]:
            self.batches.append(len(items))
            return [function(item) for item in reversed(items)][::-1]

    responses = [
        _count(1500),
        _count(900),
        _count(600),
        _page(["acme/old"]),
        _page(["acme/new", "acme/old"]),
    ]
    expected, _ = _search(list(responses))
    recording = Recording()
    fake = FakeHttpClient(list(responses))
    search = RestCandidateSearch(RestClient(fake, _BASE), FakeRunLogger(), recording)

    found = search.candidates(Language.PYTHON, _QUERY)

    assert found == expected
    assert recording.batches == [1, 2, 2]  # 1 faixa, as 2 metades, depois as 2 listas de faixa
