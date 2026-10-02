from urllib.parse import parse_qs, urlsplit

import pytest

from revarq.adapters.github.http.http_types import HttpResponse
from revarq.adapters.github.rest.rest_client import RestClient
from revarq.adapters.github.rest.rest_repository_search import RestRepositorySearch
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_http_client import FakeHttpClient, json_response
from tests.fakes.fake_run_logger import FakeRunLogger

_BASE = "https://api.github.com"
_NEXT = {"link": '<https://api.github.com/search/repositories?page=2>; rel="next"'}


def _page(names: list[str], has_next: bool = False) -> HttpResponse:
    items: list[object] = [{"full_name": name} for name in names]
    return json_response({"items": items}, headers=_NEXT if has_next else None)


def _search(
    responses: list[HttpResponse], limit: int, language: Language = Language.JAVA
) -> tuple[tuple[RepoId, ...], FakeHttpClient, FakeRunLogger]:
    fake = FakeHttpClient(responses)
    logger = FakeRunLogger()
    found = RestRepositorySearch(RestClient(fake, _BASE), logger).search(language, 500, limit)
    return found, fake, logger


def test_first_request_carries_the_documented_query() -> None:
    _, fake, _ = _search([_page(["a/one"])], 100)

    request = fake.requests[0]
    parts = urlsplit(request.url)
    params = {key: value[0] for key, value in parse_qs(parts.query).items()}
    assert parts.path == "/search/repositories"
    assert params == {
        "q": "language:Java stars:>=500 fork:false archived:false",
        "sort": "stars",
        "order": "desc",
        "per_page": "100",
    }
    assert request.scope == "search-java"


@pytest.mark.parametrize(
    ("language", "name"),
    [(Language.JAVA, "Java"), (Language.TYPESCRIPT, "TypeScript"), (Language.PYTHON, "Python")],
)
def test_language_uses_the_github_name(language: Language, name: str) -> None:
    _, fake, _ = _search([_page(["a/one"])], 100, language)

    q = parse_qs(urlsplit(fake.requests[0].url).query)["q"][0]
    assert q.startswith(f"language:{name} ")


def test_two_pages_are_concatenated_in_order() -> None:
    found, fake, _ = _search([_page(["a/one", "a/two"], True), _page(["a/three"])], 150)

    assert [repo.full_name for repo in found] == ["a/one", "a/two", "a/three"]
    assert len(fake.requests) == 2


def test_result_is_cut_at_the_limit_without_extra_pages() -> None:
    found, fake, _ = _search([_page(["a/one", "a/two", "a/three"], True)], 2)

    assert [repo.full_name for repo in found] == ["a/one", "a/two"]
    assert len(fake.requests) == 1


def test_max_pages_follows_the_limit() -> None:
    pages = [_page([f"a/r{i}"], True) for i in range(2)]
    found, fake, _ = _search(pages, 200)

    assert len(found) == 2
    assert len(fake.requests) == 2


def test_repeated_repositories_are_removed() -> None:
    found, _, _ = _search([_page(["a/one", "A/One", "a/two"])], 10)

    assert [repo.full_name for repo in found] == ["a/one", "a/two"]


def test_invalid_item_is_skipped_and_logged() -> None:
    found, _, logger = _search([_page(["a/one", "not-a-repo", "a/two"])], 10)

    assert [repo.full_name for repo in found] == ["a/one", "a/two"]
    assert len(logger.failures) == 1
    unit, reason = logger.failures[0]
    assert unit == "search-java"
    assert "not-a-repo" in reason


@pytest.mark.parametrize("limit", [0, -1, 1001])
def test_limit_out_of_range_is_a_contract_violation(limit: int) -> None:
    with pytest.raises(ContractViolation):
        _search([], limit)


@pytest.mark.parametrize("limit", [1, 1000])
def test_limit_bounds_are_accepted(limit: int) -> None:
    found, _, _ = _search([_page(["a/one"])], limit)

    assert len(found) == 1
