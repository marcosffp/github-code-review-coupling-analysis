"""Escolhe a estratégia de cada porta do GitHub pela configuração (strategy + factory)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Final

from revarq.adapters.github.graphql.candidate_prefetch import GraphQLCandidatePrefetch
from revarq.adapters.github.graphql.commit_activity_source import GraphQLCommitActivitySource
from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.pull_request_source import GraphQLPullRequestSource
from revarq.adapters.github.graphql.release_source import GraphQLReleaseSource
from revarq.adapters.github.graphql.repository_info import GraphQLRepositoryInfoSource
from revarq.adapters.github.graphql.window_commit_source import GraphQLWindowCommitSource
from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.rest.rest_candidate_search import RestCandidateSearch
from revarq.adapters.github.rest.rest_client import RestClient
from revarq.adapters.github.rest.rest_repository_search import RestRepositorySearch
from revarq.config.github_config import GitHubConfig, GitHubStrategy
from revarq.domain.errors import ConfigurationError
from revarq.ports.candidate_prefetch import CandidatePrefetch
from revarq.ports.candidate_search import CandidateSearch
from revarq.ports.commit_activity import CommitActivitySource
from revarq.ports.merged_count import MergedCountSource
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.release_source import ReleaseSource
from revarq.ports.repository_info import RepositoryInfoSource
from revarq.ports.repository_search import RepositorySearch
from revarq.ports.run_logger import RunLogger
from revarq.ports.search_tally import SearchTally
from revarq.ports.snapshot_source import WindowCommitSource

__all__ = ["GitHubSourceFactory"]


@dataclass(frozen=True, slots=True)
class _Context:
    """O que um construtor de estratégia precisa para montar o adapter."""

    config: GitHubConfig
    http: HttpClient
    logger: RunLogger
    tally: SearchTally | None = None

    def graphql(self) -> GraphQLClient:
        return GraphQLClient(self.http, self.config.graphql_url)

    def rest(self) -> RestClient:
        return RestClient(self.http, self.config.api_url)


type _Builder[T] = Callable[[_Context], T]
type _Registry[T] = Mapping[GitHubStrategy, _Builder[T]]


def _rest_search(context: _Context) -> RepositorySearch:
    return RestRepositorySearch(context.rest(), context.logger)


def _graphql_info(context: _Context) -> RepositoryInfoSource:
    return GraphQLRepositoryInfoSource(context.graphql(), context.config.manifest_files)


def _graphql_releases(context: _Context) -> ReleaseSource:
    return GraphQLReleaseSource(context.graphql(), context.logger)


def _graphql_pull_requests(context: _Context) -> PullRequestSource:
    return GraphQLPullRequestSource(
        context.graphql(), context.logger, context.config.pull_request_page_size, context.tally
    )


_SEARCH: Final[_Registry[RepositorySearch]] = MappingProxyType({GitHubStrategy.REST: _rest_search})
_INFO: Final[_Registry[RepositoryInfoSource]] = MappingProxyType(
    {GitHubStrategy.GRAPHQL: _graphql_info}
)
_RELEASES: Final[_Registry[ReleaseSource]] = MappingProxyType(
    {GitHubStrategy.GRAPHQL: _graphql_releases}
)
_PULL_REQUESTS: Final[_Registry[PullRequestSource]] = MappingProxyType(
    {GitHubStrategy.GRAPHQL: _graphql_pull_requests}
)


def _select[T](port: str, strategy: GitHubStrategy, registry: _Registry[T], context: _Context) -> T:
    builder = registry.get(strategy)
    if builder is None:
        available = ", ".join(sorted(name.value for name in registry))
        raise ConfigurationError(
            f"github.strategies.{port} = {strategy.value} is not implemented yet; "
            f"available: {available}"
        )
    return builder(context)


class GitHubSourceFactory:
    """Entrega a implementação de cada porta do GitHub conforme ``github.strategies``."""

    def __init__(
        self,
        config: GitHubConfig,
        http: HttpClient,
        logger: RunLogger,
        tally: SearchTally | None = None,
    ) -> None:
        self._context = _Context(config, http, logger, tally)

    def repository_search(self) -> RepositorySearch:
        strategy = self._context.config.strategies.repository_search
        return _select("repository_search", strategy, _SEARCH, self._context)

    def repository_info(self) -> RepositoryInfoSource:
        strategy = self._context.config.strategies.repository_info
        return _select("repository_info", strategy, _INFO, self._context)

    def releases(self) -> ReleaseSource:
        strategy = self._context.config.strategies.releases
        return _select("releases", strategy, _RELEASES, self._context)

    def pull_requests(self) -> PullRequestSource:
        strategy = self._context.config.strategies.pull_requests
        return _select("pull_requests", strategy, _PULL_REQUESTS, self._context)

    def window_commits(self) -> WindowCommitSource:
        """O commit do branch padrão numa data; só existe a estratégia GraphQL (sem chave)."""
        return GraphQLWindowCommitSource(self._context.graphql())

    def candidate_search(self) -> CandidateSearch:
        """A lista de candidatos do protocolo; só existe a estratégia REST (sem chave)."""
        return RestCandidateSearch(self._context.rest(), self._context.logger)

    def merged_counts(self) -> MergedCountSource:
        """Contagem barata de PRs integrados; só existe a estratégia GraphQL (sem chave)."""
        return GraphQLRepositoryInfoSource(
            self._context.graphql(), self._context.config.manifest_files
        )

    def candidate_prefetch(
        self, span: tuple[datetime, datetime], batch_size: int
    ) -> CandidatePrefetch:
        """Metadados e contagem da janela em lote; só existe a estratégia GraphQL (sem chave)."""
        return GraphQLCandidatePrefetch(
            self._context.graphql(), self._context.config.manifest_files, span, batch_size
        )

    def commit_activity(self) -> CommitActivitySource:
        """Commits com e sem PR; só existe a estratégia GraphQL (sem chave)."""
        return GraphQLCommitActivitySource(self._context.graphql())
