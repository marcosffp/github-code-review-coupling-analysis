import copy
import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from revarq.adapters.github.graphql.connection_completion import complete_pull_request
from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.http.http_types import HttpResponse
from revarq.domain.errors import PermanentError
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "pull_request_node.json"
_ENDPOINT = "https://api.github.com/graphql"
_SCOPE = "acme__widget"


def _node() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return loaded


def _page_info(has_next: bool, cursor: str | None) -> dict[str, object]:
    return {"hasNextPage": has_next, "endCursor": cursor}


def _truncated(name: str, nodes: Sequence[object], cursor: str = "c0") -> dict[str, object]:
    node = _node()
    node[name] = {"pageInfo": _page_info(True, cursor), "nodes": list(nodes)}
    return node


def _extra_page(
    name: str, nodes: Sequence[object], has_next: bool = False, cursor: str | None = None
) -> HttpResponse:
    connection = {"pageInfo": _page_info(has_next, cursor), "nodes": list(nodes)}
    return json_response({"data": {"node": {name: connection}}})


def _run(
    node: dict[str, object], *responses: HttpResponse
) -> tuple[dict[str, object], FakeHttpClient]:
    fake = FakeHttpClient(responses)
    completed = complete_pull_request(GraphQLClient(fake, _ENDPOINT), node, _SCOPE)
    return dict(completed), fake


def _variables(fake: FakeHttpClient, index: int) -> object:
    body = fake.requests[index].json_body
    assert body is not None
    return body["variables"]


def _nodes_of(node: dict[str, object], name: str) -> list[object]:
    connection = node[name]
    assert isinstance(connection, dict)
    nodes = connection["nodes"]
    assert isinstance(nodes, list)
    return nodes


def test_nothing_to_complete_makes_no_requests() -> None:
    node = _node()

    completed, fake = _run(node)

    assert completed == node
    assert fake.requests == []


def test_reviews_get_an_extra_page() -> None:
    first = {"author": None, "submittedAt": "2025-03-01T00:00:00Z", "body": "a"}
    second = {"author": None, "submittedAt": "2025-03-02T00:00:00Z", "body": "b"}
    third = {"author": None, "submittedAt": "2025-03-03T00:00:00Z", "body": "c"}

    completed, fake = _run(
        _truncated("reviews", [first]),
        _extra_page("reviews", [first, second], True, "c2"),
        _extra_page("reviews", [third]),
    )

    assert _nodes_of(completed, "reviews") == [first, second, third]
    assert completed["reviews"] == {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": [first, second, third],
    }
    assert _variables(fake, 0) == {"id": "PR_kwDOAbCdEs5Xyz12", "after": None}
    assert _variables(fake, 1) == {"id": "PR_kwDOAbCdEs5Xyz12", "after": "c2"}
    body = fake.requests[0].json_body
    assert body is not None
    assert "... on PullRequest" in str(body["query"])
    assert "reviews(first: 100, after: $after)" in str(body["query"])
    assert fake.requests[0].scope == _SCOPE


def test_files_with_two_extra_pages() -> None:
    files = [{"path": f"f{i}", "additions": i, "deletions": 0} for i in range(5)]

    completed, fake = _run(
        _truncated("files", files[:1]),
        _extra_page("files", files[:2], True, "c1"),
        _extra_page("files", files[2:4], True, "c2"),
        _extra_page("files", files[4:]),
    )

    assert _nodes_of(completed, "files") == files
    assert len(fake.requests) == 3


@pytest.mark.parametrize("name", ["labels", "comments", "commits", "reviewThreads"])
def test_every_connection_can_be_completed(name: str) -> None:
    extra: list[object] = [{"name": "x"}]

    completed, fake = _run(_truncated(name, []), _extra_page(name, extra))

    assert _nodes_of(completed, name) == extra
    body = fake.requests[0].json_body
    assert body is not None
    assert f"{name}(first: 100, after: $after)" in str(body["query"])


def test_thread_comments_are_completed_by_the_thread_id() -> None:
    node = _node()
    threads = _nodes_of(node, "reviewThreads")
    thread = threads[0]
    assert isinstance(thread, dict)
    thread["id"] = "THREAD_1"
    thread["comments"] = {"pageInfo": _page_info(True, "t0"), "nodes": []}
    comment = {"author": None, "createdAt": "2025-03-02T09:30:00Z", "path": "a"}

    completed, fake = _run(node, _extra_page("comments", [comment]))

    completed_thread = _nodes_of(completed, "reviewThreads")[0]
    assert isinstance(completed_thread, dict)
    assert completed_thread["comments"] == {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": [comment],
    }
    assert completed_thread["path"] == "src/pay/gateway.py"
    assert _variables(fake, 0) == {"id": "THREAD_1", "after": None}
    body = fake.requests[0].json_body
    assert body is not None
    assert "... on PullRequestReviewThread" in str(body["query"])


def test_threads_added_by_completion_have_their_comments_completed() -> None:
    new_thread = {
        "id": "THREAD_9",
        "path": "p",
        "comments": {"pageInfo": _page_info(True, "t0"), "nodes": []},
    }
    comment = {"author": None, "createdAt": "2025-03-02T09:30:00Z", "path": "p"}

    completed, fake = _run(
        _truncated("reviewThreads", []),
        _extra_page("reviewThreads", [new_thread]),
        _extra_page("comments", [comment]),
    )

    thread = _nodes_of(completed, "reviewThreads")[0]
    assert isinstance(thread, dict)
    assert _nodes_of(thread, "comments") == [comment]
    assert _variables(fake, 1) == {"id": "THREAD_9", "after": None}


def test_the_input_is_not_changed() -> None:
    node = _truncated("reviews", [])
    snapshot = copy.deepcopy(node)

    completed, _ = _run(node, _extra_page("reviews", [{"body": "x"}]))

    assert node == snapshot
    assert completed is not node
    assert completed["reviews"] is not node["reviews"]


def test_a_truncated_connection_without_node_id_is_a_permanent_error() -> None:
    node = _truncated("files", [])
    del node["id"]

    with pytest.raises(PermanentError, match="no id"):
        _run(node)


@pytest.mark.parametrize("page_info", [None, {"hasNextPage": "yes"}, {}])
def test_malformed_page_info_is_a_permanent_error(page_info: object) -> None:
    node = _node()
    node["files"] = {"pageInfo": page_info, "nodes": []}

    with pytest.raises(PermanentError, match="files"):
        _run(node)


def test_a_repeated_cursor_is_a_permanent_error() -> None:
    with pytest.raises(PermanentError, match="cursor repeated"):
        _run(
            _truncated("files", []),
            _extra_page("files", [], True, "same"),
            _extra_page("files", [], True, "same"),
        )


def test_null_connections_are_left_for_the_mapper() -> None:
    node = _node()
    node["labels"] = None

    completed, fake = _run(node)

    assert completed["labels"] is None
    assert fake.requests == []


def test_completion_keeps_the_total_count_of_the_connection() -> None:
    node = _truncated("commits", [])
    connection = node["commits"]
    assert isinstance(connection, dict)
    connection["totalCount"] = 250
    extra = [{"commit": {"oid": "a" * 40}}]

    completed, _ = _run(node, _extra_page("commits", extra))

    assert completed["commits"] == {
        "totalCount": 250,
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": extra,
    }


def test_rich_fields_are_requested_when_completing() -> None:
    _, fake = _run(_truncated("reviews", []), _extra_page("reviews", []))

    body = fake.requests[0].json_body
    assert body is not None
    query = str(body["query"])
    assert "state body submittedAt commit { oid }" in query
    assert "authorAssociation" in query


def test_thread_comment_completion_requests_text_and_ids() -> None:
    node = _node()
    thread = _nodes_of(node, "reviewThreads")[0]
    assert isinstance(thread, dict)
    thread["id"] = "THREAD_1"
    thread["comments"] = {"pageInfo": _page_info(True, "t0"), "nodes": []}

    _, fake = _run(node, _extra_page("comments", []))

    body = fake.requests[0].json_body
    assert body is not None
    assert "body createdAt path line replyTo { id } pullRequestReview { id }" in str(body["query"])
