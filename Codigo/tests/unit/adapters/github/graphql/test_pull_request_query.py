import json
import re
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.pull_request_query import (
    PULL_REQUEST_FIELDS,
    fetch_issue_count,
    fetch_search_page,
    search_query,
)
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.pull_request_mapping import pull_request_from_node
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "pull_request_node.json"
_ENDPOINT = "https://api.github.com/graphql"

type Tree = dict[str, "Tree"]


def _fixture_node() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return loaded


def _tokens(fields: str) -> list[str]:
    without_arguments = re.sub(r"\([^)]*\)", "", fields)
    return re.findall(r"[{}]|[A-Za-z_]\w*", without_arguments)


def _parse(fields: str) -> Tree:
    """Lê a seleção de campos (sem argumentos) numa árvore de nomes."""
    root: Tree = {}
    stack = [root]
    last: str | None = None
    for token in _tokens(fields):
        if token == "{":
            assert last is not None
            stack.append(stack[-1][last])
        elif token == "}":
            stack.pop()
        else:
            stack[-1].setdefault(token, {})
            last = token
    return root


def _prune(value: object, tree: Tree) -> object:
    """Mantém do valor só o que a seleção pede, como o GitHub devolveria."""
    if isinstance(value, list):
        return [_prune(item, tree) for item in value]
    if not isinstance(value, dict) or not tree:
        return value
    return {key: _prune(value[key], sub) for key, sub in tree.items() if key in value}


def _connection_page(has_next: bool, cursor: str | None, nodes: list[object]) -> dict[str, object]:
    return {
        "issueCount": 7,
        "pageInfo": {"hasNextPage": has_next, "endCursor": cursor},
        "nodes": nodes,
    }


def _client(search: object) -> tuple[GraphQLClient, FakeHttpClient]:
    fake = FakeHttpClient([json_response({"data": {"search": search}})])
    return GraphQLClient(fake, _ENDPOINT), fake


def test_search_query_formats_utc_dates() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    end = datetime(2025, 2, 1, 12, 30, 5, tzinfo=UTC)

    query = search_query(RepoId("Acme", "Widget"), "main", start, end)

    assert query == (
        'repo:acme/widget is:pr is:merged base:"main" '
        "merged:2025-01-01T00:00:00Z..2025-02-01T12:30:05Z"
    )


def test_search_query_converts_other_offsets_to_utc() -> None:
    zone = timezone(timedelta(hours=-3))
    start = datetime(2025, 1, 1, 0, 0, tzinfo=zone)
    end = datetime(2025, 1, 2, 0, 0, tzinfo=zone)

    query = search_query(RepoId("a", "b"), "dev", start, end)

    assert query.endswith("merged:2025-01-01T03:00:00Z..2025-01-02T03:00:00Z")


def test_fetch_search_page_reads_count_nodes_and_cursor() -> None:
    node = _fixture_node()
    client, fake = _client(_connection_page(True, "cursor-1", [node]))

    page = fetch_search_page(client, "the query", 25, None, "acme__widget")

    assert page.issue_count == 7
    assert page.nodes == (node,)
    assert page.end_cursor == "cursor-1"
    body = fake.requests[0].json_body
    assert body is not None
    assert body["variables"] == {"query": "the query", "first": 25, "after": None}
    assert fake.requests[0].scope == "acme__widget"


def test_fetch_search_page_sends_the_cursor() -> None:
    client, fake = _client(_connection_page(False, None, []))

    fetch_search_page(client, "q", 10, "cursor-0", "s")

    body = fake.requests[0].json_body
    assert body is not None
    assert body["variables"] == {"query": "q", "first": 10, "after": "cursor-0"}


def test_end_cursor_is_none_without_next_page() -> None:
    client, _ = _client(_connection_page(False, "ignored-cursor", []))

    page = fetch_search_page(client, "q", 10, None, "s")

    assert page.end_cursor is None
    assert page.nodes == ()


@pytest.mark.parametrize(
    "search",
    [
        None,
        {"issueCount": "7", "pageInfo": {"hasNextPage": False}, "nodes": []},
        {"issueCount": -1, "pageInfo": {"hasNextPage": False}, "nodes": []},
        {"issueCount": 1, "pageInfo": {"hasNextPage": False}, "nodes": None},
        {"issueCount": 1, "pageInfo": {"hasNextPage": False}, "nodes": [1]},
        {"issueCount": 1, "pageInfo": None, "nodes": []},
        {"issueCount": 1, "pageInfo": {"hasNextPage": "yes"}, "nodes": []},
        {"issueCount": 1, "pageInfo": {"hasNextPage": True, "endCursor": ""}, "nodes": []},
    ],
)
def test_malformed_search_is_a_permanent_error(search: object) -> None:
    client, _ = _client(search)

    with pytest.raises(PermanentError):
        fetch_search_page(client, "q", 10, None, "s")


def test_search_document_uses_the_fields_fragment() -> None:
    client, fake = _client(_connection_page(False, None, []))

    fetch_search_page(client, "q", 10, None, "s")

    body = fake.requests[0].json_body
    assert body is not None
    assert str(body["query"]).count(PULL_REQUEST_FIELDS) == 1
    assert "search(query: $query, type: ISSUE" in str(body["query"])


def test_fields_select_every_field_the_mapper_reads() -> None:
    full = _fixture_node()
    selected = _prune(full, _parse(PULL_REQUEST_FIELDS))

    assert isinstance(selected, dict)
    assert pull_request_from_node(JsonReader(selected)) == pull_request_from_node(JsonReader(full))


def test_a_field_missing_from_the_selection_would_be_caught() -> None:
    tree = _parse(PULL_REQUEST_FIELDS.replace("baseRefName", ""))

    selected = _prune(_fixture_node(), tree)

    assert isinstance(selected, dict)
    with pytest.raises(PermanentError, match="baseRefName"):
        pull_request_from_node(JsonReader(selected))


def test_every_connection_is_paged_and_has_an_id_to_complete_by() -> None:
    tree = _parse(PULL_REQUEST_FIELDS)

    assert "id" in tree
    for name in ("labels", "reviews", "reviewThreads", "comments", "commits", "files"):
        assert "pageInfo" in tree[name]
    assert "id" in tree["reviewThreads"]["nodes"]
    assert "pageInfo" in tree["reviewThreads"]["nodes"]["comments"]


def test_search_query_quotes_the_branch() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)

    query = search_query(RepoId("a", "b"), "feature/x y", start, start)

    assert 'base:"feature/x y"' in query


def test_search_query_rejects_a_branch_with_a_quote() -> None:
    start = datetime(2025, 1, 1, tzinfo=UTC)

    with pytest.raises(ContractViolation, match="branch"):
        search_query(RepoId("a", "b"), 'main" is:open', start, start)


def test_fetch_issue_count_does_not_ask_for_pull_request_fields() -> None:
    fake = FakeHttpClient([json_response({"data": {"search": {"issueCount": 1234}}})])

    count = fetch_issue_count(GraphQLClient(fake, _ENDPOINT), "the query", "s")

    assert count == 1234
    body = fake.requests[0].json_body
    assert body is not None
    assert body["variables"] == {"q": "the query"}
    document = str(body["query"])
    assert "issueCount" in document
    assert "baseRefName" not in document
    assert "nodes" not in document


def test_fetch_issue_count_rejects_a_malformed_count() -> None:
    fake = FakeHttpClient([json_response({"data": {"search": {"issueCount": None}}})])

    with pytest.raises(PermanentError):
        fetch_issue_count(GraphQLClient(fake, _ENDPOINT), "q", "s")


def test_connection_sizes() -> None:
    assert "reviews(first: 50)" in PULL_REQUEST_FIELDS
    assert "reviewThreads(first: 50)" in PULL_REQUEST_FIELDS
    assert "comments(first: 50)" in PULL_REQUEST_FIELDS
    assert "comments(first: 20)" in PULL_REQUEST_FIELDS
    assert "commits(first: 100)" in PULL_REQUEST_FIELDS
    assert "files(first: 100)" in PULL_REQUEST_FIELDS
    assert "labels(first: 20)" in PULL_REQUEST_FIELDS
