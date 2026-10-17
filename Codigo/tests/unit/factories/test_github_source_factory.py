from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from revarq.adapters.github.fallback_merged_count import FallbackMergedCount
from revarq.adapters.github.graphql.commit_activity_source import GraphQLCommitActivitySource
from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
from revarq.adapters.github.graphql.pull_request_source import GraphQLPullRequestSource
from revarq.adapters.github.graphql.release_source import GraphQLReleaseSource
from revarq.adapters.github.graphql.repository_info import GraphQLRepositoryInfoSource
from revarq.adapters.github.graphql.window_commit_source import GraphQLWindowCommitSource
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.rest.rest_candidate_search import RestCandidateSearch
from revarq.adapters.github.rest.rest_repository_search import RestRepositorySearch
from revarq.config.github_config import GitHubStrategy
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.factories.github_source_factory import GitHubSourceFactory
from tests.fakes.fake_http_client import FakeHttpClient, json_response
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.github_config_builders import build_github_config


def _factory(**strategies: GitHubStrategy) -> GitHubSourceFactory:
    config = build_github_config()
    config = replace(config, strategies=replace(config.strategies, **strategies))
    return GitHubSourceFactory(config, FakeHttpClient([]), FakeRunLogger())


def test_the_pull_request_source_records_its_searches_in_the_given_tally() -> None:
    tally = InMemorySearchTally()
    empty = {"data": {"search": {"issueCount": 0}}}
    page = {
        "data": {
            "search": {
                "issueCount": 0,
                "pageInfo": {"hasNextPage": False, "endCursor": None},
                "nodes": [],
            }
        }
    }
    http = FakeHttpClient([json_response(empty), json_response(page)])
    factory = GitHubSourceFactory(build_github_config(), http, FakeRunLogger(), tally)
    repo = RepoId("acme", "widget")

    factory.pull_requests().merged_between(
        repo, "main", datetime(2025, 1, 1, tzinfo=UTC), datetime(2025, 2, 1, tzinfo=UTC)
    )

    totals = tally.totals(repo)
    assert totals is not None
    assert totals.issue_count_sum == 0


def test_default_config_builds_the_expected_adapters() -> None:
    factory = _factory()

    assert isinstance(factory.repository_search(), RestRepositorySearch)
    assert isinstance(factory.repository_info(), GraphQLRepositoryInfoSource)
    assert isinstance(factory.releases(), GraphQLReleaseSource)
    assert isinstance(factory.pull_requests(), GraphQLPullRequestSource)


@pytest.mark.parametrize(
    ("port", "strategy", "available"),
    [
        ("repository_search", GitHubStrategy.GRAPHQL, "rest"),
        ("repository_info", GitHubStrategy.REST, "graphql"),
        ("releases", GitHubStrategy.REST, "graphql"),
        ("pull_requests", GitHubStrategy.REST, "graphql"),
    ],
)
def test_unimplemented_strategy_names_the_config_key(
    port: str, strategy: GitHubStrategy, available: str
) -> None:
    factory = _factory(**{port: strategy})

    with pytest.raises(ConfigurationError) as raised:
        getattr(factory, port)()

    assert str(raised.value) == (
        f"github.strategies.{port} = {strategy.value} is not implemented yet; "
        f"available: {available}"
    )


class _Stop(Exception):
    pass


class _RecordingHttp:
    def __init__(self) -> None:
        self.requests: list[HttpRequest] = []

    def send(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        raise _Stop


def test_all_sources_send_through_the_same_http_client() -> None:
    config = build_github_config()
    http = _RecordingHttp()
    factory = GitHubSourceFactory(config, http, FakeRunLogger())
    repo = RepoId("owner", "name")
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    calls: list[Callable[[], object]] = [
        lambda: factory.repository_search().search(Language.PYTHON, 100, 10),
        lambda: factory.repository_info().metadata(repo),
        lambda: factory.releases().tags(repo),
        lambda: factory.pull_requests().merged_between(repo, "main", moment, moment),
    ]

    for call in calls:
        with pytest.raises(_Stop):
            call()

    urls = [request.url for request in http.requests]
    assert len(urls) == len(calls)
    assert urls[0].startswith(config.api_url)
    assert not urls[0].startswith(config.graphql_url)
    assert all(url.startswith(config.graphql_url) for url in urls[1:])


def test_the_window_commit_source_is_graphql_and_has_no_strategy_key() -> None:
    assert isinstance(_factory().window_commits(), GraphQLWindowCommitSource)


def test_the_protocol_selection_sources_have_no_strategy_key() -> None:
    factory = _factory()

    assert isinstance(factory.candidate_search(), RestCandidateSearch)
    assert isinstance(factory.merged_counts(), FallbackMergedCount)
    assert isinstance(factory.commit_activity(), GraphQLCommitActivitySource)
