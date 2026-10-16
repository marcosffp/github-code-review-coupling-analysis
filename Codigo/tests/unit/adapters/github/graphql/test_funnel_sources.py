import json
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.github.graphql.commit_activity_source import GraphQLCommitActivitySource
from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.repository_info import GraphQLRepositoryInfoSource
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.repository_metadata_mapping import (
    repository_metadata_from_json,
)
from revarq.domain.errors import ContractViolation
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_REPO = RepoId("acme", "widgets")
_START = datetime(2024, 1, 1, tzinfo=UTC)
_END = datetime(2024, 12, 31, tzinfo=UTC)
_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "repository_metadata.json"
_MANIFESTS: dict[Language, tuple[str, ...]] = {
    Language.TYPESCRIPT: ("package.json",),
    Language.PYTHON: ("pyproject.toml",),
}


class _Executor:
    def __init__(self, *pages: Mapping[str, object]) -> None:
        self._pages = list(pages)
        self.requests: list[tuple[str, Mapping[str, object], str]] = []

    def execute(
        self, query: str, variables: Mapping[str, object], scope: str
    ) -> Mapping[str, object]:
        self.requests.append((query, variables, scope))
        return self._pages.pop(0)


def _node(date: str, prs: int) -> dict[str, object]:
    return {"committedDate": date, "associatedPullRequests": {"totalCount": prs}}


def _page(*nodes: dict[str, object], cursor: str | None = None) -> dict[str, object]:
    info = {"hasNextPage": cursor is not None, "endCursor": cursor}
    history = {"nodes": list(nodes), "pageInfo": info}
    return {"repository": {"defaultBranchRef": {"target": {"history": history}}}}


def test_commit_counts_follow_pages_and_count_commits_without_a_pull_request() -> None:
    executor = _Executor(
        _page(_node("2024-02-01T00:00:00Z", 1), _node("2024-03-01T00:00:00Z", 0), cursor="c1"),
        _page(_node("2024-04-01T00:00:00Z", 0), _node("2024-05-01T00:00:00Z", 2)),
    )

    counts = GraphQLCommitActivitySource(executor).commit_counts(_REPO, _START, _END)

    assert counts == CommitCounts(4, 2)
    assert len(executor.requests) == 2
    assert executor.requests[1][1]["after"] == "c1"


def test_commit_counts_filter_the_slack_around_the_interval() -> None:
    executor = _Executor(
        _page(
            _node("2024-01-01T00:00:00Z", 0),  # o início é exclusivo
            _node("2024-12-31T00:00:00Z", 0),  # o fim é inclusivo
            _node("2024-12-31T00:00:01Z", 0),  # folga da consulta
        )
    )

    counts = GraphQLCommitActivitySource(executor).commit_counts(_REPO, _START, _END)

    assert counts == CommitCounts(1, 1)
    variables = executor.requests[0][1]
    assert variables["since"] == "2023-12-31T23:59:59Z"
    assert variables["until"] == "2024-12-31T00:00:01Z"
    assert executor.requests[0][2] == "acme__widgets"


def test_commit_counts_reject_naive_datetimes() -> None:
    with pytest.raises(ContractViolation):
        GraphQLCommitActivitySource(_Executor()).commit_counts(
            _REPO,
            datetime(2024, 1, 1),  # noqa: DTZ001
            _END,
        )


def test_merged_count_between_uses_an_inclusive_range() -> None:
    fake = FakeHttpClient([json_response({"data": {"search": {"issueCount": 1234}}})])
    source = GraphQLRepositoryInfoSource(GraphQLClient(fake, "https://x/graphql"), _MANIFESTS)

    count = source.merged_count_between(_REPO, _START, _END)

    body = fake.requests[0].json_body
    assert body is not None
    assert count == 1234
    expected = "repo:acme/widgets is:pr is:merged merged:2024-01-01T00:00:00Z..2024-12-31T00:00:00Z"
    assert body["variables"] == {"query": expected}


def test_merged_count_between_can_be_limited_to_the_base_branch() -> None:
    fake = FakeHttpClient([json_response({"data": {"search": {"issueCount": 7}}})])
    source = GraphQLRepositoryInfoSource(GraphQLClient(fake, "https://x/graphql"), _MANIFESTS)

    assert source.merged_count_between(_REPO, _START, _END, "main") == 7

    body = fake.requests[0].json_body
    assert body is not None
    expected = (
        'repo:acme/widgets is:pr is:merged base:"main" '
        "merged:2024-01-01T00:00:00Z..2024-12-31T00:00:00Z"
    )
    assert body["variables"] == {"query": expected}


def test_a_branch_name_with_a_quote_is_refused_before_the_query() -> None:
    source = GraphQLRepositoryInfoSource(
        GraphQLClient(FakeHttpClient([]), "https://x/graphql"), _MANIFESTS
    )

    with pytest.raises(ContractViolation):
        source.merged_count_between(_REPO, _START, _END, 'ma"in')


def _fixture() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return loaded


def test_metadata_maps_the_universe_fields() -> None:
    node = _fixture() | {
        "createdAt": "2019-05-01T10:00:00Z",
        "licenseInfo": {"spdxId": "MIT"},
        "primaryLanguage": {"name": "Python"},
        "languages": {
            "totalSize": 1000,
            "edges": [
                {"size": 800, "node": {"name": "Python"}},
                {"size": 200, "node": {"name": "Shell"}},
            ],
        },
        "gitmodules": {"__typename": "Blob"},
        "rootTree": {"entries": [{"name": f"f{i}"} for i in range(6)]},
        "vendorTree": {"entries": [{"name": "a"}, {"name": "b"}]},
        "thirdPartyTree": None,
    }

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.created_at == datetime(2019, 5, 1, 10, tzinfo=UTC)
    assert metadata.license_spdx == "MIT"
    assert metadata.primary_language_share == 0.8
    assert metadata.has_gitmodules is True
    assert metadata.vendored_ratio == 0.25  # 2 de 8 entradas


def test_metadata_without_a_license_or_gitmodules() -> None:
    node = _fixture() | {
        "createdAt": "2019-05-01T10:00:00Z",
        "licenseInfo": None,
        "languages": {"totalSize": 0, "edges": []},
        "gitmodules": None,
        "rootTree": {"entries": []},
        "vendorTree": None,
        "thirdPartyTree": None,
    }

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.license_spdx is None
    assert metadata.primary_language_share is None
    assert metadata.has_gitmodules is False
    assert metadata.vendored_ratio == 0.0


def test_the_query_selects_the_universe_fields() -> None:
    fake = FakeHttpClient([json_response({"data": {"repository": _fixture()}})])
    source = GraphQLRepositoryInfoSource(GraphQLClient(fake, "https://x/graphql"), _MANIFESTS)

    source.metadata(_REPO)

    body = fake.requests[0].json_body
    assert body is not None
    query = str(body["query"])
    for needle in ("createdAt", "licenseInfo { spdxId }", "totalSize", "HEAD:.gitmodules"):
        assert needle in query


def _ci_node(root: list[str], workflows: list[str] | None) -> dict[str, object]:
    return _fixture() | {
        "rootTree": {"entries": [{"name": name} for name in root]},
        "workflowsTree": None
        if workflows is None
        else {"entries": [{"name": n} for n in workflows]},
    }


def test_a_github_actions_workflow_counts_as_continuous_integration() -> None:
    node = _ci_node(["src", ".github"], ["test.yml"])

    assert repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS).has_ci is True


@pytest.mark.parametrize("name", [".travis.yml", ".circleci", "Jenkinsfile", ".gitlab-ci.yml"])
def test_a_known_ci_file_in_the_root_counts_as_continuous_integration(name: str) -> None:
    node = _ci_node(["src", name], None)

    assert repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS).has_ci is True


def test_a_repository_without_ci_files_has_no_ci() -> None:
    node = _ci_node(["src", "README.md", ".github"], [])

    assert repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS).has_ci is False


def test_without_the_root_tree_the_ci_presence_is_unknown() -> None:
    node = _fixture() | {"rootTree": None}

    assert repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS).has_ci is None


def test_the_query_also_looks_at_the_workflows_folder() -> None:
    fake = FakeHttpClient([json_response({"data": {"repository": _fixture()}})])
    source = GraphQLRepositoryInfoSource(GraphQLClient(fake, "https://x/graphql"), _MANIFESTS)

    source.metadata(_REPO)

    assert fake.requests[0].json_body is not None
    assert "HEAD:.github/workflows" in str(fake.requests[0].json_body["query"])
