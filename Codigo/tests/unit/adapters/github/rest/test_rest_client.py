import pytest

from revarq.adapters.github.http.http_types import HttpResponse
from revarq.adapters.github.rest.rest_client import RestClient
from revarq.domain.errors import (
    ConfigurationError,
    ContractViolation,
    FailFastAbort,
    PermanentError,
    TransientError,
)
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_BASE = "https://api.github.com"


def _client(*responses: HttpResponse) -> tuple[RestClient, FakeHttpClient]:
    fake = FakeHttpClient(responses)
    return RestClient(fake, _BASE), fake


def _page(items: list[int], next_url: str | None = None) -> HttpResponse:
    headers = {"Link": f'<{next_url}>; rel="next", <{_BASE}/last>; rel="last"'} if next_url else {}
    return json_response({"items": items}, headers=headers)


def test_get_json_returns_body() -> None:
    client, _ = _client(json_response({"total_count": 2}))

    assert client.get_json("/search/repositories", {}, "search-python") == {"total_count": 2}


def test_url_has_sorted_and_encoded_parameters() -> None:
    client, fake = _client(json_response({}))

    client.get_json("/search/repositories", {"q": "language:python stars:>=5", "page": "1"}, "s")

    assert fake.requests[0].url == (
        "https://api.github.com/search/repositories?page=1&q=language%3Apython+stars%3A%3E%3D5"
    )


def test_url_without_parameters_has_no_query_string() -> None:
    client, fake = _client(json_response({}))

    client.get_json("/rate_limit", {}, "s")

    assert fake.requests[0].url == "https://api.github.com/rate_limit"


def test_base_url_trailing_slash_is_tolerated() -> None:
    fake = FakeHttpClient([json_response({})])

    RestClient(fake, _BASE + "/").get_json("/rate_limit", {}, "s")

    assert fake.requests[0].url == "https://api.github.com/rate_limit"


def test_sends_github_headers_and_scope() -> None:
    client, fake = _client(json_response({}))

    client.get_json("/x", {}, "repo-9")

    request = fake.requests[0]
    assert request.method == "GET"
    assert request.scope == "repo-9"
    assert request.headers["Accept"] == "application/vnd.github+json"
    assert request.headers["X-GitHub-Api-Version"] == "2022-11-28"


def test_path_without_leading_slash_is_contract_violation() -> None:
    client, _ = _client()

    with pytest.raises(ContractViolation):
        client.get_json("search", {}, "s")


def test_get_pages_follows_next_until_there_is_none() -> None:
    second = f"{_BASE}/search/repositories?page=2"
    client, fake = _client(_page([1], second), _page([2]))

    pages = list(client.get_pages("/search/repositories", {"page": "1"}, "s", max_pages=5))

    assert pages == [{"items": [1]}, {"items": [2]}]
    assert [request.url for request in fake.requests] == [
        f"{_BASE}/search/repositories?page=1",
        second,
    ]


def test_get_pages_respects_max_pages() -> None:
    client, fake = _client(
        _page([1], f"{_BASE}/p2"), _page([2], f"{_BASE}/p3"), _page([3], f"{_BASE}/p4")
    )

    pages = list(client.get_pages("/p1", {}, "s", max_pages=2))

    assert len(pages) == 2
    assert len(fake.requests) == 2


def test_get_pages_is_lazy() -> None:
    client, fake = _client(_page([1], f"{_BASE}/p2"), _page([2]))

    iterator = client.get_pages("/p1", {}, "s", max_pages=5)
    next(iterator)

    assert len(fake.requests) == 1


def test_invalid_max_pages_is_contract_violation_immediately() -> None:
    client, _ = _client()

    with pytest.raises(ContractViolation):
        client.get_pages("/p1", {}, "s", max_pages=0)


def test_next_link_to_another_host_is_rejected() -> None:
    client, fake = _client(_page([1], "https://evil.example.com/steal"))

    with pytest.raises(PermanentError, match="host"):
        list(client.get_pages("/p1", {}, "s", max_pages=5))

    assert len(fake.requests) == 1


def test_link_header_without_next_stops() -> None:
    response = json_response({"items": []}, headers={"link": f'<{_BASE}/first>; rel="first"'})
    client, fake = _client(response)

    assert len(list(client.get_pages("/p1", {}, "s", max_pages=5))) == 1
    assert len(fake.requests) == 1


def test_401_is_configuration_error() -> None:
    client, _ = _client(json_response({"message": "Bad credentials"}, status=401))

    with pytest.raises(ConfigurationError):
        client.get_json("/x", {}, "s")


@pytest.mark.parametrize("status", [403, 404, 410])
def test_other_4xx_is_permanent_error(status: int) -> None:
    client, _ = _client(json_response({"message": "no"}, status=status))

    with pytest.raises(PermanentError, match=str(status)):
        client.get_json("/x", {}, "s")


def test_5xx_is_transient_error() -> None:
    client, _ = _client(json_response({}, status=502))

    with pytest.raises(TransientError, match="502"):
        client.get_json("/x", {}, "s")


def test_unexpected_status_is_permanent_error() -> None:
    client, _ = _client(json_response({}, status=304))

    with pytest.raises(PermanentError, match="304"):
        client.get_json("/x", {}, "s")


def test_error_status_in_a_later_page_is_classified() -> None:
    client, _ = _client(_page([1], f"{_BASE}/p2"), json_response({}, status=404))

    with pytest.raises(PermanentError, match="404"):
        list(client.get_pages("/p1", {}, "s", max_pages=5))


@pytest.mark.parametrize("status", [400, 422])
def test_a_malformed_request_aborts_the_stage(status: int) -> None:
    client, _ = _client(json_response({"message": "no"}, status=status))

    with pytest.raises(FailFastAbort, match=str(status)):
        client.get_json("/x", {}, "s")
