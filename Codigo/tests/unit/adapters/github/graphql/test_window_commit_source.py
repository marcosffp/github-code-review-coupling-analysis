from collections.abc import Mapping
from datetime import UTC, datetime

import pytest

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.window_commit_source import GraphQLWindowCommitSource
from revarq.domain.errors import ContractViolation, PermanentError, RepositoryUnavailable
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_REPO = RepoId("acme", "widgets")
_MOMENT = datetime(2024, 6, 30, 0, 0, 0, tzinfo=UTC)
_ENDPOINT = "https://api.github.com/graphql"


class _Executor:
    def __init__(self, data: Mapping[str, object]) -> None:
        self._data = data
        self.requests: list[tuple[str, Mapping[str, object], str]] = []

    def execute(
        self, query: str, variables: Mapping[str, object], scope: str
    ) -> Mapping[str, object]:
        self.requests.append((query, variables, scope))
        return self._data


def _history(*nodes: tuple[str, str], name: str = "master") -> dict[str, object]:
    history = {"nodes": [{"oid": oid, "committedDate": date} for oid, date in nodes]}
    target = {"__typename": "Commit", "history": history}
    return {"repository": {"defaultBranchRef": {"name": name, "target": target}}}


def _source(data: Mapping[str, object]) -> tuple[GraphQLWindowCommitSource, _Executor]:
    executor = _Executor(data)
    return GraphQLWindowCommitSource(executor), executor


def test_asks_for_the_default_branch_history_until_the_moment_plus_one_second() -> None:
    source, executor = _source(_history(("a" * 40, "2024-06-29T10:00:00Z")))

    source.last_commit_until(_REPO, _MOMENT)

    query, variables, scope = executor.requests[0]
    assert "defaultBranchRef" in query
    assert "history(first: 10, until: $until)" in query
    assert "oid committedDate" in query
    assert "GitTimestamp!" in query
    assert variables == {"owner": "acme", "name": "widgets", "until": "2024-06-30T00:00:01Z"}
    assert scope == "acme__widgets"


def test_does_not_depend_on_the_name_of_the_default_branch() -> None:
    source, executor = _source(_history(("b" * 40, "2024-06-29T10:00:00Z"), name="develop"))

    commit = source.last_commit_until(_REPO, _MOMENT)

    assert commit is not None
    assert commit.sha == Sha("b" * 40)
    assert "develop" not in executor.requests[0][0]


def test_a_commit_exactly_at_the_moment_is_returned() -> None:
    source, _ = _source(_history(("c" * 40, "2024-06-30T00:00:00Z")))

    commit = source.last_commit_until(_REPO, _MOMENT)

    assert commit is not None
    assert commit.committed_at == _MOMENT


def test_a_commit_in_the_extra_second_is_skipped_for_the_one_before() -> None:
    data = _history(("d" * 40, "2024-06-30T00:00:01Z"), ("e" * 40, "2024-06-29T23:59:59Z"))

    commit = _source(data)[0].last_commit_until(_REPO, _MOMENT)

    assert commit is not None
    assert commit.sha == Sha("e" * 40)


def test_no_commit_up_to_the_moment_gives_none() -> None:
    assert _source(_history())[0].last_commit_until(_REPO, _MOMENT) is None


def test_an_empty_repository_gives_none() -> None:
    data: dict[str, object] = {"repository": {"defaultBranchRef": None}}

    assert _source(data)[0].last_commit_until(_REPO, _MOMENT) is None


def test_a_missing_repository_is_unavailable() -> None:
    with pytest.raises(RepositoryUnavailable):
        _source({"repository": None})[0].last_commit_until(_REPO, _MOMENT)


def test_a_default_branch_that_is_not_a_commit_is_an_error() -> None:
    data = {"repository": {"defaultBranchRef": {"name": "x", "target": {"__typename": "Tag"}}}}

    with pytest.raises(PermanentError, match="not a commit"):
        _source(data)[0].last_commit_until(_REPO, _MOMENT)


def test_a_page_of_only_later_commits_is_an_error_not_a_guess() -> None:
    data = _history(*[(f"{n}" * 40, "2024-06-30T00:00:01Z") for n in range(1, 4)])

    with pytest.raises(PermanentError, match="cannot pick"):
        _source(data)[0].last_commit_until(_REPO, _MOMENT)


def test_a_malformed_node_is_a_permanent_error() -> None:
    data = _history(("f" * 40, "yesterday"))

    with pytest.raises(PermanentError, match="committedDate"):
        _source(data)[0].last_commit_until(_REPO, _MOMENT)


def test_a_naive_moment_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="timezone-aware"):
        _source(_history())[0].last_commit_until(_REPO, datetime(2024, 6, 30))  # noqa: DTZ001


def test_works_through_the_graphql_client() -> None:
    body = {"data": _history(("a" * 40, "2024-06-29T10:00:00Z"))}
    fake = FakeHttpClient([json_response(body)])
    source = GraphQLWindowCommitSource(GraphQLClient(fake, _ENDPOINT))

    commit = source.last_commit_until(_REPO, _MOMENT)

    assert commit is not None
    assert commit.sha == Sha("a" * 40)
    assert len(fake.requests) == 1
