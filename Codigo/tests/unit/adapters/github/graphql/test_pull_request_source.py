import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.pull_request_source import GraphQLPullRequestSource
from revarq.adapters.github.http.http_types import HttpResponse
from revarq.domain.errors import (
    ConfigurationError,
    ContractViolation,
    FailFastAbort,
    PermanentError,
    TransientError,
)
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_http_client import FakeHttpClient, json_response
from tests.fakes.fake_run_logger import FakeRunLogger

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "pull_request_node.json"
_ENDPOINT = "https://api.github.com/graphql"
_REPO = RepoId("acme", "widget")
_START = datetime(2025, 3, 1, tzinfo=UTC)
_END = datetime(2025, 3, 31, tzinfo=UTC)
_INSIDE = datetime(2025, 3, 10, tzinfo=UTC)


def _iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _node(number: int = 42, merged_at: datetime | None = _INSIDE) -> dict[str, object]:
    node: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    node["number"] = number
    node["createdAt"] = "2025-01-01T00:00:00Z"
    node["mergedAt"] = None if merged_at is None else _iso(merged_at)
    return node


def _page(
    nodes: list[dict[str, object]],
    count: int | None = None,
    next_cursor: str | None = None,
) -> HttpResponse:
    search = {
        "issueCount": len(nodes) if count is None else count,
        "pageInfo": {"hasNextPage": next_cursor is not None, "endCursor": next_cursor},
        "nodes": nodes,
    }
    return json_response({"data": {"search": search}})


def _count(count: int) -> HttpResponse:
    return json_response({"data": {"search": {"issueCount": count}}})


def _extra(name: str, nodes: Sequence[object]) -> HttpResponse:
    connection = {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": list(nodes)}
    return json_response({"data": {"node": {name: connection}}})


def _run(
    *responses: HttpResponse | Exception,
    start: datetime = _START,
    end: datetime = _END,
    page_size: int = 2,
    known: frozenset[int] = frozenset(),
) -> tuple[tuple[PullRequest, ...], FakeHttpClient, FakeRunLogger]:
    fake = FakeHttpClient(responses)
    logger = FakeRunLogger()
    source = GraphQLPullRequestSource(GraphQLClient(fake, _ENDPOINT), logger, page_size)
    return source.merged_between(_REPO, "main", start, end, known=known), fake, logger


def _variables(fake: FakeHttpClient, index: int) -> dict[str, object]:
    body = fake.requests[index].json_body
    assert body is not None
    variables = body["variables"]
    assert isinstance(variables, dict)
    return variables


def test_one_interval_with_two_pages_sorted_by_number() -> None:
    prs, fake, logger = _run(
        _count(3),
        _page([_node(30), _node(10)], count=3, next_cursor="c1"),
        _page([_node(20)], count=3),
    )

    assert [pr.number for pr in prs] == [10, 20, 30]
    assert len(fake.requests) == 3
    assert logger.failures == []


def test_count_is_cheap_and_pages_use_the_configured_size() -> None:
    _, fake, _ = _run(
        _count(3),
        _page([_node(1), _node(2)], count=3, next_cursor="c1"),
        _page([_node(3)], count=3),
    )

    count_body = fake.requests[0].json_body
    assert count_body is not None
    assert "baseRefName" not in str(count_body["query"])
    assert (_variables(fake, 1)["first"], _variables(fake, 1)["after"]) == (2, None)
    assert (_variables(fake, 2)["first"], _variables(fake, 2)["after"]) == (2, "c1")
    query = _variables(fake, 1)["query"]
    assert query == (
        'repo:acme/widget is:pr is:merged base:"main" '
        "merged:2025-03-01T00:00:00Z..2025-03-31T00:00:00Z"
    )
    assert fake.requests[1].scope == "acme__widget"


def test_the_window_is_exclusive_at_start_and_inclusive_at_end() -> None:
    nodes = [
        _node(1, _START),
        _node(2, _START + timedelta(seconds=1)),
        _node(3, _END),
        _node(4, _END + timedelta(seconds=1)),
        _node(5, _START - timedelta(seconds=1)),
    ]

    prs, _, logger = _run(_count(5), _page(nodes, count=5), page_size=10)

    assert [pr.number for pr in prs] == [2, 3]
    assert logger.failures == []


def test_anomalous_nodes_are_skipped_and_logged_under_the_repo() -> None:
    missing_title = _node(7)
    del missing_title["title"]
    merged_before_created = _node(8)
    merged_before_created["createdAt"] = "2025-06-01T00:00:00Z"
    null_connection = _node(9)
    null_connection["labels"] = None

    prs, _, logger = _run(
        _count(4),
        _page([_node(6), missing_title, merged_before_created, null_connection], count=4),
        page_size=10,
    )

    assert [pr.number for pr in prs] == [6]
    assert [unit for unit, _ in logger.failures] == ["acme__widget"] * 3
    reasons = [reason for _, reason in logger.failures]
    assert reasons[0].startswith("PR #7: ")
    assert "title" in reasons[0]
    assert reasons[1].startswith("PR #8: ")
    assert "before created_at" in reasons[1]
    assert reasons[2].startswith("PR #9: ")
    assert "labels" in reasons[2]


def test_a_node_without_a_readable_number_is_logged_too() -> None:
    broken = _node()
    del broken["number"]

    prs, _, logger = _run(_count(1), _page([broken], count=1))

    assert prs == ()
    assert len(logger.failures) == 1
    assert logger.failures[0][1].startswith("PR #?: ")


def test_a_merged_node_without_merged_at_is_logged_not_dropped_silently() -> None:
    prs, _, logger = _run(_count(1), _page([_node(11, merged_at=None)], count=1))

    assert prs == ()
    assert logger.failures == [("acme__widget", "PR #11: merged pull request has no mergedAt")]


def test_known_pull_requests_are_neither_completed_nor_mapped_nor_logged() -> None:
    broken_but_known = _node(7)
    del broken_but_known["title"]
    truncated_but_known = _node(8)
    truncated_but_known["comments"] = {
        "totalCount": 99,
        "pageInfo": {"hasNextPage": True, "endCursor": "x"},
        "nodes": [],
    }

    prs, fake, logger = _run(
        _count(3),
        _page([_node(6), broken_but_known, truncated_but_known], count=3),
        page_size=10,
        known=frozenset({7, 8}),
    )

    assert [pr.number for pr in prs] == [6]
    assert len(fake.requests) == 2  # a contagem e a página; nenhuma conexão foi completada
    assert logger.failures == []


def test_a_client_permanent_error_propagates() -> None:
    with pytest.raises(PermanentError):
        _run(json_response({"errors": [{"type": "NOT_FOUND", "message": "gone"}]}))


def test_a_client_error_while_paging_propagates() -> None:
    with pytest.raises(FailFastAbort, match="HTTP 400"):
        _run(_count(1), json_response({}, status=400))


def test_pull_requests_repeated_across_intervals_appear_once() -> None:
    shared_at = _START + timedelta(days=15)
    prs, fake, _ = _run(
        _count(1500),
        _count(1),
        _count(1),
        _page([_node(1, _START + timedelta(days=1)), _node(2, shared_at)], count=2),
        _page([_node(2, shared_at), _node(3, _END)], count=2),
        page_size=10,
    )

    assert [pr.number for pr in prs] == [1, 2, 3]
    assert len(fake.requests) == 5
    left = str(_variables(fake, 3)["query"])
    right = str(_variables(fake, 4)["query"])
    middle = _iso(_START + (_END - _START) / 2)
    assert left.endswith(f"merged:2025-03-01T00:00:00Z..{middle}")
    assert right.endswith(f"merged:{middle}..2025-03-31T00:00:00Z")


def test_a_pr_merged_exactly_at_the_split_point_is_kept_once() -> None:
    middle = _START + (_END - _START) / 2
    prs, _, _ = _run(
        _count(1500),
        _count(1),
        _count(1),
        _page([_node(1, middle)], count=1),
        _page([_node(1, middle)], count=1),
        page_size=10,
    )

    assert [pr.number for pr in prs] == [1]


def test_connections_are_completed_before_mapping() -> None:
    node = _node(5)
    node["files"] = {
        "pageInfo": {"hasNextPage": True, "endCursor": "f1"},
        "nodes": [{"path": "a", "additions": 1, "deletions": 0}],
    }
    extra_files = [
        {"path": "a", "additions": 1, "deletions": 0},
        {"path": "b", "additions": 2, "deletions": 3},
    ]

    prs, fake, _ = _run(_count(1), _page([node], count=1), _extra("files", extra_files))

    assert [file.path for file in prs[0].files] == ["a", "b"]
    assert _variables(fake, 2) == {"id": "PR_kwDOAbCdEs5Xyz12", "after": None}


def test_an_empty_result_is_an_empty_tuple() -> None:
    prs, fake, logger = _run(_count(0), _page([], count=0))

    assert prs == ()
    assert logger.failures == []
    assert len(fake.requests) == 2


def test_a_repeated_page_cursor_is_a_permanent_error() -> None:
    with pytest.raises(PermanentError, match="cursor repeated"):
        _run(
            _count(9),
            _page([_node(1)], count=9, next_cursor="same"),
            _page([_node(2)], count=9, next_cursor="same"),
        )


def test_an_interval_that_cannot_be_split_is_a_permanent_error() -> None:
    with pytest.raises(PermanentError, match="cannot be split"):
        _run(_count(5000), start=_START, end=_START + timedelta(seconds=1))


def test_completion_failures_skip_only_that_pr() -> None:
    no_id = _node(7)
    del no_id["id"]
    no_id["files"] = _truncated_files()
    gone = _node(8)
    gone["files"] = _truncated_files()
    gone_response = json_response({"errors": [{"type": "NOT_FOUND", "message": "gone"}]})

    prs, _, logger = _run(
        _count(3),
        _page([_node(6), no_id, gone], count=3),
        _page([], count=0),  # repair of #7: the narrow search finds nothing
        gone_response,
        gone_response,  # repair of #8: smaller pages fail the same way
        _page([], count=0),
        page_size=10,
    )

    assert [pr.number for pr in prs] == [6]
    assert [unit for unit, _ in logger.failures] == ["acme__widget"] * 2
    assert logger.failures[0][1].startswith("PR #7: ")
    assert "no id" in logger.failures[0][1]
    assert logger.failures[1][1].startswith("PR #8: ")
    assert "gone" in logger.failures[1][1]


def test_a_truncated_pr_is_repaired_with_a_narrow_search_before_it_is_dropped() -> None:
    broken = _node(7)
    del broken["id"]
    broken["files"] = _truncated_files()
    good = _node(7)

    prs, fake, logger = _run(_count(1), _page([broken], count=1), _page([good], count=1))

    assert [pr.number for pr in prs] == [7]
    assert logger.failures == []
    narrow = _variables(fake, 2)
    assert narrow["first"] == 1
    assert narrow["query"] == (
        'repo:acme/widget is:pr is:merged base:"main" '
        "merged:2025-03-10T00:00:00Z..2025-03-10T00:00:00Z"
    )


def test_a_truncated_pr_is_repaired_with_a_smaller_page_size() -> None:
    node = _node(5)
    node["files"] = _truncated_files()
    extra = [{"path": "b", "additions": 2, "deletions": 3}]
    first_try = json_response({"errors": [{"type": "NOT_FOUND", "message": "gone"}]})

    prs, fake, logger = _run(_count(1), _page([node], count=1), first_try, _extra("files", extra))

    assert [pr.number for pr in prs] == [5]
    assert logger.failures == []
    assert "first: 100" in str(fake.requests[2].json_body)
    assert "first: 20" in str(fake.requests[3].json_body)


@pytest.mark.parametrize(("status", "error"), [(500, TransientError), (401, ConfigurationError)])
def test_transient_and_configuration_errors_in_completion_propagate(
    status: int, error: type[Exception]
) -> None:
    node = _node(7)
    node["files"] = _truncated_files()

    with pytest.raises(error):
        _run(_count(1), _page([node], count=1), json_response({}, status=status))


def test_a_pr_at_the_split_point_is_completed_once() -> None:
    middle = _START + (_END - _START) / 2
    node = _node(1, middle)
    node["files"] = _truncated_files()

    prs, fake, _ = _run(
        _count(1500),
        _count(1),
        _count(1),
        _page([node], count=1),
        _extra("files", [{"path": "a", "additions": 1, "deletions": 0}]),
        _page([node], count=1),
        page_size=10,
    )

    assert [pr.number for pr in prs] == [1]
    assert len(fake.requests) == 6


def test_an_anomalous_pr_merged_exactly_at_start_is_neither_completed_nor_logged() -> None:
    node = _node(7, _START)
    del node["title"]
    node["files"] = _truncated_files()

    prs, fake, logger = _run(_count(1), _page([node], count=1))

    assert prs == ()
    assert len(fake.requests) == 2
    assert logger.failures == []


def test_an_anomalous_pr_in_two_intervals_is_logged_once() -> None:
    middle = _START + (_END - _START) / 2
    node = _node(7, middle)
    del node["title"]

    prs, _, logger = _run(
        _count(1500),
        _count(1),
        _count(1),
        _page([node], count=1),
        _page([node], count=1),
        page_size=10,
    )

    assert prs == ()
    assert len(logger.failures) == 1
    assert logger.failures[0][1].startswith("PR #7: ")


def test_results_growing_above_the_cap_while_paging_are_an_error() -> None:
    with pytest.raises(PermanentError, match="grew above the cap"):
        _run(_count(900), _page([_node(1)], count=1001))


def _truncated_files() -> dict[str, object]:
    return {
        "pageInfo": {"hasNextPage": True, "endCursor": "f1"},
        "nodes": [{"path": "a", "additions": 1, "deletions": 0}],
    }


_RICH_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "pull_request_node_rich.json"


def _rich_node(number: int = 77) -> dict[str, Any]:
    node: dict[str, Any] = json.loads(_RICH_FIXTURE.read_text(encoding="utf-8"))
    node["number"] = number
    node["createdAt"] = "2025-01-01T00:00:00Z"
    node["mergedAt"] = _iso(_INSIDE)
    return node


def _review_node(identifier: str) -> dict[str, object]:
    return {
        "id": identifier,
        "author": None,
        "authorAssociation": "NONE",
        "state": "COMMENTED",
        "body": f"text {identifier}",
        "submittedAt": "2025-03-02T10:00:00Z",
        "commit": None,
    }


def test_rich_pull_request_keeps_text_and_ids_end_to_end() -> None:
    prs, _, logger = _run(_count(1), _page([_rich_node()], count=1))

    assert logger.failures == []
    (pr,) = prs
    assert pr.truncated is False
    assert pr.reviews[0].body.startswith("The billing module")
    assert pr.review_comments[0].id == "PRRC_1"
    assert pr.conversation_comments[0].body == "Ready for review."


def test_a_truncated_connection_that_completes_is_not_marked_truncated() -> None:
    node = _rich_node()
    node["reviews"] = {
        "pageInfo": {"hasNextPage": True, "endCursor": "r1"},
        "nodes": [_review_node("PRR_a")],
    }
    extra = [_review_node("PRR_a"), _review_node("PRR_b")]

    prs, fake, logger = _run(_count(1), _page([node], count=1), _extra("reviews", extra))

    assert logger.failures == []
    assert [review.id for review in prs[0].reviews] == ["PRR_a", "PRR_b"]
    assert prs[0].truncated is False
    assert len(fake.requests) == 3


def test_a_connection_github_cannot_complete_marks_the_pull_request_truncated() -> None:
    node = _rich_node()
    node["commits"]["totalCount"] = 400  # o GitHub entrega no máximo 250 commits por PR
    node["commits"]["pageInfo"] = {"hasNextPage": True, "endCursor": "c1"}
    commits = [
        {"commit": {"oid": f"{i:040x}", "committedDate": "2025-03-01T00:00:00Z", "author": None}}
        for i in range(1, 251)
    ]

    prs, _, logger = _run(_count(1), _page([node], count=1), _extra("commits", commits))

    assert logger.failures == []
    assert prs[0].truncated is True
    assert prs[0].commit_count == 400
    assert len(prs[0].commits) == 250


@pytest.mark.parametrize("page_size", [0, -1, 101])
def test_page_size_must_be_positive(page_size: int) -> None:
    with pytest.raises(ContractViolation):
        _run(page_size=page_size)
