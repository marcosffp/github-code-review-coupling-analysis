from datetime import UTC, datetime

import pytest

from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.github.http.staleness import request_horizon


def _graphql(**variables: object) -> HttpRequest:
    return HttpRequest(
        "POST", "https://api.github.com/graphql", "repo", json_body={"variables": variables}
    )


def test_the_horizon_is_the_latest_instant_of_the_search_range() -> None:
    request = _graphql(query="repo:a/b is:pr merged:2023-06-30T23:59:59Z..2026-10-23T23:59:59Z")

    assert request_horizon(request) == datetime(2026, 10, 23, 23, 59, 59, tzinfo=UTC)


def test_a_history_query_takes_its_until_instant() -> None:
    request = _graphql(until="2026-10-24T00:00:00Z", owner="a", name="b")

    assert request_horizon(request) == datetime(2026, 10, 24, tzinfo=UTC)


def test_instants_in_an_encoded_rest_url_are_found_too() -> None:
    url = "https://api.github.com/search/repositories?q=created%3A2008-01-01T00%3A00%3A00Z..2026-10-24T00%3A00%3A00Z"

    assert request_horizon(HttpRequest("GET", url, "s")) == datetime(2026, 10, 24, tzinfo=UTC)


@pytest.mark.parametrize(
    "request_",
    [
        _graphql(owner="a", name="b", manifest_0="HEAD:package.json"),
        HttpRequest("GET", "https://api.github.com/repos/a/b/pulls/12", "repo"),
    ],
)
def test_a_request_without_a_period_has_no_horizon(request_: HttpRequest) -> None:
    assert request_horizon(request_) is None
