import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.repository_info import GraphQLRepositoryInfoSource
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.repository_metadata_mapping import (
    repository_metadata_from_json,
)
from revarq.domain.errors import ContractViolation, PermanentError, RepositoryUnavailable
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_http_client import FakeHttpClient, json_response
from tests.fakes.graphql_selection import prune_to_selection, selection_shape

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "repository_metadata.json"
_ENDPOINT = "https://api.github.com/graphql"
_REPO = RepoId("acme", "widgets")
_MANIFESTS: dict[Language, tuple[str, ...]] = {
    Language.JAVA: ("pom.xml", "build.gradle", "build.gradle.kts"),
    Language.TYPESCRIPT: ("package.json",),
    Language.PYTHON: ("pyproject.toml", "setup.py", "setup.cfg"),
}
_ALIASES = tuple(
    f"manifest_{index}: object(expression: $manifest_{index}) {{ __typename }}"
    for index in range(7)
)
_MANIFEST_VARIABLES = {
    "manifest_0": "HEAD:build.gradle",
    "manifest_1": "HEAD:build.gradle.kts",
    "manifest_2": "HEAD:package.json",
    "manifest_3": "HEAD:pom.xml",
    "manifest_4": "HEAD:pyproject.toml",
    "manifest_5": "HEAD:setup.cfg",
    "manifest_6": "HEAD:setup.py",
}


def _fixture() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return loaded


def _source(*bodies: object) -> tuple[GraphQLRepositoryInfoSource, FakeHttpClient]:
    fake = FakeHttpClient([json_response(body) for body in bodies])
    return GraphQLRepositoryInfoSource(GraphQLClient(fake, _ENDPOINT), _MANIFESTS), fake


def _body(fake: FakeHttpClient, index: int = 0) -> dict[str, object]:
    body = fake.requests[index].json_body
    assert body is not None
    return dict(body)


def test_query_selects_the_manifest_aliases_in_order() -> None:
    source, fake = _source({"data": {"repository": _fixture()}})

    source.metadata(_REPO)

    query = str(_body(fake)["query"])
    positions = [query.index(alias) for alias in _ALIASES]
    assert positions == sorted(positions)


def test_query_header_variables_and_scope() -> None:
    source, fake = _source({"data": {"repository": _fixture()}})

    source.metadata(_REPO)

    body = _body(fake)
    assert "repository(owner: $owner, name: $name)" in str(body["query"])
    assert "pullRequests(states: MERGED) { totalCount }" in str(body["query"])
    assert body["variables"] == {"owner": "acme", "name": "widgets", **_MANIFEST_VARIABLES}
    assert "$manifest_0: String!" in str(body["query"])
    assert fake.requests[0].scope == "acme__widgets"
    assert fake.requests[0].url == _ENDPOINT


def _query_and_variables(file_name: str) -> tuple[object, object]:
    fake = FakeHttpClient([json_response({"data": {"repository": _fixture()}})])
    source = GraphQLRepositoryInfoSource(
        GraphQLClient(fake, _ENDPOINT), {Language.JAVA: (file_name,)}
    )
    source.metadata(_REPO)
    body = _body(fake)
    return body["query"], body["variables"]


def test_manifest_name_with_a_quote_travels_as_a_variable() -> None:
    quoted_query, quoted_variables = _query_and_variables('we"ird.xml')
    plain_query, _ = _query_and_variables("plain.xml")

    assert quoted_variables == {
        "owner": "acme",
        "name": "widgets",
        "manifest_0": 'HEAD:we"ird.xml',
    }
    assert quoted_query == plain_query
    assert "ird" not in str(quoted_query)


def test_metadata_is_mapped_from_the_fixture() -> None:
    source, _ = _source({"data": {"repository": _fixture()}})

    metadata = source.metadata(_REPO)

    assert metadata.repo_id == _REPO
    assert metadata.stars == 4321
    assert metadata.merged_pr_total == 812
    assert metadata.default_branch == "main"
    assert metadata.has_build_manifest is True
    assert metadata.topics == ("widgets", "java")


def test_null_repository_is_a_permanent_error() -> None:
    source, _ = _source({"data": {"repository": None}})

    with pytest.raises(RepositoryUnavailable, match="repository not found: acme/widgets"):
        source.metadata(_REPO)


def test_missing_repository_key_is_a_format_error_not_not_found() -> None:
    source, _ = _source({"data": {}})

    with pytest.raises(PermanentError, match=r"repository: missing field") as raised:
        source.metadata(_REPO)

    assert "not found" not in str(raised.value)


def test_query_selects_every_field_the_mapper_reads() -> None:
    source, fake = _source({"data": {"repository": _fixture()}})
    source.metadata(_REPO)
    shape = selection_shape(str(_body(fake)["query"]), "repository")

    pruned = prune_to_selection(_fixture(), shape)

    assert isinstance(pruned, dict)
    metadata = repository_metadata_from_json(_REPO, JsonReader(pruned), _MANIFESTS)
    assert metadata.has_build_manifest is True
    assert metadata.topics == ("widgets", "java")
    assert metadata.last_commit_at.year == 2026


def test_the_selection_check_detects_a_missing_field() -> None:
    shape = selection_shape("query { repository { stargazerCount } }", "repository")

    pruned = prune_to_selection(_fixture(), shape)

    assert isinstance(pruned, dict)
    with pytest.raises(PermanentError):
        repository_metadata_from_json(_REPO, JsonReader(pruned), _MANIFESTS)


def test_merged_count_sends_the_search_with_a_full_utc_timestamp() -> None:
    source, fake = _source({"data": {"search": {"issueCount": 37}}})
    since = datetime(2026, 3, 1, 23, 30, tzinfo=timezone(timedelta(hours=-3)))

    count = source.merged_pull_request_count(_REPO, since)

    body = _body(fake)
    assert count == 37
    assert body["query"] == (
        "query($query: String!) { search(query: $query, type: ISSUE) { issueCount } }"
    )
    assert body["variables"] == {
        "query": "repo:acme/widgets is:pr is:merged merged:>=2026-03-02T02:30:00Z"
    }
    assert fake.requests[0].scope == "acme__widgets"


def test_merged_count_rejects_a_naive_datetime() -> None:
    source, fake = _source()

    with pytest.raises(ContractViolation):
        source.merged_pull_request_count(_REPO, datetime(2026, 3, 1))  # noqa: DTZ001

    assert fake.requests == []


def test_merged_count_without_a_number_is_a_permanent_error() -> None:
    source, _ = _source({"data": {"search": {"issueCount": "many"}}})

    with pytest.raises(PermanentError):
        source.merged_pull_request_count(_REPO, datetime(2026, 3, 1, tzinfo=UTC))
