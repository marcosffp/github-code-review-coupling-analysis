from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote

import pytest

from revarq.adapters.github.fallback_merged_count import FallbackMergedCount
from revarq.adapters.github.rest.rest_client import RestClient
from revarq.adapters.github.rest.rest_merged_count import RestMergedCount
from revarq.domain.errors import PermanentError, RepositoryUnavailable, TransientError
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_http_client import FakeHttpClient, json_response
from tests.fakes.fake_run_logger import FakeRunLogger

_REPO = RepoId("acme", "widgets")
_START = datetime(2023, 7, 1, tzinfo=UTC)
_END = datetime(2026, 10, 23, 23, 59, 59, tzinfo=UTC)


class _Source:
    def __init__(self, result: int | Exception) -> None:
        self.result = result
        self.calls = 0

    def merged_count_between(self, *args: Any, **kwargs: Any) -> int:
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _fallback(first: int | Exception, second: int | Exception) -> tuple[FallbackMergedCount, Any]:
    primary, secondary = _Source(first), _Source(second)
    return FallbackMergedCount(primary, secondary, FakeRunLogger()), (primary, secondary)


def test_a_graphql_failure_uses_the_rest_count() -> None:
    source, (primary, secondary) = _fallback(TransientError("502"), 41)

    assert source.merged_count_between(_REPO, _START, _END, "main") == 41
    assert (primary.calls, secondary.calls) == (1, 1)


def test_a_working_graphql_count_never_touches_the_rest_api() -> None:
    source, (_, secondary) = _fallback(30, 41)

    assert source.merged_count_between(_REPO, _START, _END) == 30
    assert secondary.calls == 0


def test_a_missing_repository_is_not_retried_on_the_other_api() -> None:
    source, (_, secondary) = _fallback(RepositoryUnavailable("gone"), 41)

    with pytest.raises(RepositoryUnavailable):
        source.merged_count_between(_REPO, _START, _END)
    assert secondary.calls == 0


def test_when_both_fail_the_error_surfaces_so_t6_is_falha_not_reprova() -> None:
    source, _ = _fallback(PermanentError("bad count"), TransientError("503"))

    with pytest.raises(TransientError):
        source.merged_count_between(_REPO, _START, _END)


def test_the_rest_count_asks_the_search_issues_endpoint_with_the_same_query() -> None:
    http = FakeHttpClient([json_response({"total_count": 57})])

    count = RestMergedCount(RestClient(http, "https://api.github.com")).merged_count_between(
        _REPO, _START, _END, "main"
    )

    assert count == 57
    url = http.requests[0].url
    decoded = unquote(url)
    assert "/search/issues" in decoded
    assert "per_page=1" in decoded
    assert 'base:"main"' in decoded
    assert "merged:2023-07-01" in decoded
