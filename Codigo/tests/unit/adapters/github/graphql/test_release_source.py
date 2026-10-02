import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.graphql_executor import GraphQLExecutor
from revarq.adapters.github.graphql.release_source import GraphQLReleaseSource, _NotFoundGuard
from revarq.adapters.github.http.http_types import HttpResponse
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.tag_mapping import tags_from_refs
from revarq.domain.errors import PermanentError, RepositoryUnavailable
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.tag import Tag
from tests.fakes.fake_http_client import FakeHttpClient, json_response
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.graphql_selection import prune_to_selection, selection_shape

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "tag_refs_page.json"
_ENDPOINT = "https://api.github.com/graphql"
_REPO = RepoId("acme", "widgets")
_SHA_A = "a" * 40
_SHA_B = "b" * 40


def _page_json() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return loaded


def _commit_node(name: str, oid: str) -> dict[str, object]:
    target = {"__typename": "Commit", "oid": oid, "committedDate": "2024-05-06T07:08:09Z"}
    return {"name": name, "target": target}


def _page(nodes: list[object], cursor: str | None = None) -> HttpResponse:
    page_info = {"hasNextPage": cursor is not None, "endCursor": cursor}
    refs = {"nodes": nodes, "pageInfo": page_info}
    return json_response({"data": {"repository": {"refs": refs}}})


def _source(*responses: HttpResponse) -> tuple[GraphQLReleaseSource, FakeHttpClient, FakeRunLogger]:
    fake = FakeHttpClient(responses)
    logger = FakeRunLogger()
    return GraphQLReleaseSource(GraphQLClient(fake, _ENDPOINT), logger), fake, logger


def _variables(fake: FakeHttpClient, index: int) -> object:
    body = fake.requests[index].json_body
    assert body is not None
    return body["variables"]


def test_two_pages_are_read_in_order() -> None:
    source, fake, _ = _source(
        _page([_commit_node("v1", _SHA_A)], "cursor-1"), _page([_commit_node("v2", _SHA_B)])
    )

    tags = source.tags(_REPO)

    assert [tag.name for tag in tags] == ["v1", "v2"]
    assert _variables(fake, 0) == {"owner": "acme", "name": "widgets", "after": None}
    assert _variables(fake, 1) == {"owner": "acme", "name": "widgets", "after": "cursor-1"}
    assert {request.scope for request in fake.requests} == {"acme__widgets"}


def test_query_text_asks_for_tag_refs_in_pages_of_100() -> None:
    source, fake, _ = _source(_page([]))

    source.tags(_REPO)

    body = fake.requests[0].json_body
    assert body is not None
    query = str(body["query"])
    assert 'refs(refPrefix: "refs/tags/", first: 100, after: $after)' in query
    assert "repository(owner: $owner, name: $name)" in query


def test_annotated_tag_resolves_to_the_commit_behind_it() -> None:
    annotated = {
        "name": "v3",
        "target": {
            "__typename": "Tag",
            "oid": "c" * 40,
            "target": {
                "__typename": "Commit",
                "oid": _SHA_B,
                "committedDate": "2023-01-02T03:04:05Z",
            },
        },
    }
    source, _, _ = _source(_page([annotated]))

    assert source.tags(_REPO) == (
        Tag("v3", Sha(_SHA_B), datetime(2023, 1, 2, 3, 4, 5, tzinfo=UTC)),
    )


def test_discarded_tag_is_logged_with_the_repository() -> None:
    tree = {"name": "tree-tag", "target": {"__typename": "Tree", "oid": _SHA_A}}
    source, _, logger = _source(_page([_commit_node("v1", _SHA_A), tree]))

    tags = source.tags(_REPO)

    assert [tag.name for tag in tags] == ["v1"]
    assert len(logger.failures) == 1
    unit, reason = logger.failures[0]
    assert unit == "acme__widgets"
    assert "tree-tag" in reason


def test_null_repository_is_not_found_with_the_full_name() -> None:
    source, _, _ = _source(json_response({"data": {"repository": None}}))

    with pytest.raises(RepositoryUnavailable, match="repository not found: acme/widgets"):
        source.tags(_REPO)


def test_missing_repository_key_is_a_format_error_not_not_found() -> None:
    source, _, _ = _source(json_response({"data": {}}))

    with pytest.raises(PermanentError) as raised:
        source.tags(_REPO)

    assert "not found" not in str(raised.value)


def test_query_selects_every_field_the_tag_mapper_reads() -> None:
    source, fake, _ = _source(_page([]))
    source.tags(_REPO)
    body = fake.requests[0].json_body
    assert body is not None
    shape = selection_shape(str(body["query"]), "repository", "refs", "nodes")

    nodes = prune_to_selection(_page_json()["nodes"], shape)

    assert isinstance(nodes, list)
    mapped = tags_from_refs(JsonReader(node) for node in nodes)
    assert [tag.name for tag in mapped.items] == ["v1.0.0", "v2.0.0"]
    assert len(mapped.skipped) == 1
    assert "target is a Tree" in mapped.skipped[0]


def test_the_selection_check_detects_a_missing_field() -> None:
    shape = selection_shape(
        "query { repository { refs { nodes { name } } } }", "repository", "refs", "nodes"
    )

    nodes = prune_to_selection(_page_json()["nodes"], shape)

    assert isinstance(nodes, list)
    mapped = tags_from_refs(JsonReader(node) for node in nodes)
    assert mapped.items == ()
    assert len(mapped.skipped) == 3


def test_client_and_guard_satisfy_the_executor_protocol() -> None:
    client = GraphQLClient(FakeHttpClient([]), _ENDPOINT)

    as_client: GraphQLExecutor = client
    as_guard: GraphQLExecutor = _NotFoundGuard(client, _REPO)

    assert as_client is client
    assert isinstance(as_guard, _NotFoundGuard)
