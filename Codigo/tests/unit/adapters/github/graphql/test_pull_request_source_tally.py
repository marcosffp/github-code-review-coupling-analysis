"""A fonte de PRs registra o que as buscas informaram (protocolo 7.12)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
from revarq.adapters.github.graphql.pull_request_source import GraphQLPullRequestSource
from revarq.adapters.github.http.http_types import HttpResponse
from revarq.domain.errors import PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.search_totals import SearchTotals
from tests.fakes.fake_http_client import FakeHttpClient, json_response
from tests.fakes.fake_run_logger import FakeRunLogger

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "pull_request_node.json"
_REPO = RepoId("acme", "widget")
_START = datetime(2025, 3, 1, tzinfo=UTC)
_END = datetime(2025, 3, 31, tzinfo=UTC)
_INSIDE = datetime(2025, 3, 10, tzinfo=UTC)


def _node(number: int, merged_at: datetime = _INSIDE) -> dict[str, object]:
    node: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    node["number"] = number
    node["createdAt"] = "2025-01-01T00:00:00Z"
    node["mergedAt"] = merged_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    return node


def _page(nodes: list[dict[str, object]], count: int, cursor: str | None = None) -> HttpResponse:
    search = {
        "issueCount": count,
        "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor},
        "nodes": nodes,
    }
    return json_response({"data": {"search": search}})


def _count(count: int) -> HttpResponse:
    return json_response({"data": {"search": {"issueCount": count}}})


class _Rig:
    def __init__(self, *responses: HttpResponse) -> None:
        self.tally = InMemorySearchTally()
        self.logger = FakeRunLogger()
        client = GraphQLClient(FakeHttpClient(responses), "https://api.github.com/graphql")
        self.source = GraphQLPullRequestSource(client, self.logger, 10, self.tally)

    def collect(self, known: frozenset[int] = frozenset()) -> list[int]:
        prs = self.source.merged_between(_REPO, "main", _START, _END, known=known)
        return [pr.number for pr in prs]

    def totals(self) -> SearchTotals | None:
        return self.tally.totals(_REPO)


def test_a_single_search_records_its_issue_count() -> None:
    rig = _Rig(_count(2), _page([_node(1), _node(2)], 2))

    assert rig.collect() == [1, 2]
    assert rig.totals() == SearchTotals(2, 0, 0, 0)


def test_the_sum_adds_the_issue_count_of_every_subinterval() -> None:
    rig = _Rig(
        _count(1500),
        _count(700),
        _count(800),
        _page([_node(1)], 700),
        _page([_node(2)], 800),
    )

    assert rig.collect() == [1, 2]
    assert rig.totals() == SearchTotals(1500, 0, 0, 0)


def test_a_pr_on_the_split_point_is_counted_by_two_searches_and_discounted_once() -> None:
    middle = _START + (_END - _START) / 2
    rig = _Rig(
        _count(1500),
        _count(1),
        _count(1),
        _page([_node(1, middle)], 1),
        _page([_node(1, middle)], 1),
    )

    assert rig.collect() == [1]
    assert rig.totals() == SearchTotals(2, 1, 0, 0)


def test_a_pr_merged_exactly_at_the_start_is_an_edge_overlap_not_an_anomaly() -> None:
    rig = _Rig(_count(2), _page([_node(1, _START), _node(2)], 2))

    assert rig.collect() == [2]
    assert rig.totals() == SearchTotals(2, 1, 0, 0)


def test_nodes_outside_the_window_are_anomalies() -> None:
    outside = [_node(1, _END + timedelta(seconds=1)), _node(2, _START - timedelta(seconds=1))]
    rig = _Rig(_count(3), _page([*outside, _node(3)], 3))

    assert rig.collect() == [3]
    assert rig.totals() == SearchTotals(3, 0, 0, 2)
    assert rig.logger.failures == []


def test_a_repeat_away_from_a_boundary_is_an_anomaly() -> None:
    rig = _Rig(_count(2), _page([_node(1), _node(1)], 2))

    assert rig.collect() == [1]
    assert rig.totals() == SearchTotals(2, 0, 0, 1)


def test_logged_failures_count_as_anomalies() -> None:
    broken = _node(7)
    del broken["title"]
    rig = _Rig(_count(2), _page([_node(6), broken], 2))

    assert rig.collect() == [6]
    assert rig.totals() == SearchTotals(2, 0, 0, 1)


def test_a_search_that_reaches_the_cap_is_recorded() -> None:
    rig = _Rig(_count(999), _page([_node(1)], 1000))

    assert rig.collect() == [1]
    assert rig.totals() == SearchTotals(1000, 0, 1, 0)


def test_a_count_of_exactly_the_cap_is_split_so_that_no_search_sits_at_the_cap() -> None:
    rig = _Rig(_count(1000), _count(500), _count(500), _page([_node(1)], 500), _page([], 500))

    assert rig.collect() == [1]
    assert rig.totals() == SearchTotals(1000, 0, 0, 0)


def test_a_search_above_the_cap_is_still_a_permanent_error() -> None:
    rig = _Rig(_count(999), _page([_node(1)], 1001))

    with pytest.raises(PermanentError, match="cap"):
        rig.collect()


def test_known_pull_requests_stay_in_the_sum_so_a_resume_is_comparable_with_storage() -> None:
    fresh = _Rig(_count(3), _page([_node(1), _node(2), _node(3)], 3))
    resumed = _Rig(_count(3), _page([_node(1), _node(2), _node(3)], 3))

    assert fresh.collect() == [1, 2, 3]
    assert resumed.collect(known=frozenset({1, 2})) == [3]
    assert resumed.totals() == fresh.totals() == SearchTotals(3, 0, 0, 0)


def test_a_known_pr_on_a_boundary_is_still_recognised_as_an_overlap() -> None:
    middle = _START + (_END - _START) / 2
    rig = _Rig(
        _count(1500),
        _count(1),
        _count(1),
        _page([_node(1, middle)], 1),
        _page([_node(1, middle)], 1),
    )

    assert rig.collect(known=frozenset({1})) == []
    assert rig.totals() == SearchTotals(2, 1, 0, 0)


def test_each_collection_starts_from_zero() -> None:
    rig = _Rig(_count(1), _page([_node(1)], 1), _count(1), _page([_node(1)], 1))

    rig.collect()
    rig.collect()

    assert rig.totals() == SearchTotals(1, 0, 0, 0)
