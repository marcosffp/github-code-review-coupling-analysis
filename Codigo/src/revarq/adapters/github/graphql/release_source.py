"""Tags de um repositório, com a data do commit, pela API GraphQL do GitHub."""

from collections.abc import Iterator, Mapping
from typing import Final

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.graphql_executor import GraphQLExecutor
from revarq.adapters.github.graphql.graphql_pagination import paginate_connection
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.tag_mapping import tags_from_refs
from revarq.domain.errors import RepositoryUnavailable
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.tag import Tag
from revarq.ports.run_logger import RunLogger

__all__ = ["GraphQLReleaseSource"]

_COMMIT_FIELDS: Final = "oid committedDate"
_TAGS_QUERY: Final = (
    "query($owner: String!, $name: String!, $after: String) "
    "{ repository(owner: $owner, name: $name) "
    '{ refs(refPrefix: "refs/tags/", first: 100, after: $after) '
    "{ nodes { name target { __typename "
    f"... on Commit {{ {_COMMIT_FIELDS} }} "
    f"... on Tag {{ target {{ __typename ... on Commit {{ {_COMMIT_FIELDS} }} }} }} "
    "} } pageInfo { hasNextPage endCursor } } } }"
)
_CONNECTION_PATH: Final = ("repository", "refs")


def _readers(nodes: Iterator[Mapping[str, object]]) -> Iterator[JsonReader]:
    prefix = ".".join(("$", *_CONNECTION_PATH, "nodes"))
    for index, node in enumerate(nodes):
        yield JsonReader(node, f"{prefix}[{index}]")


class _NotFoundGuard:
    """Executor que transforma ``repository: null`` em "não encontrado" antes da paginação.

    Um ``repository`` ausente continua sendo erro de formato, tratado pela paginação.
    """

    def __init__(self, inner: GraphQLExecutor, repo: RepoId) -> None:
        self._inner = inner
        self._repo = repo

    def execute(
        self, query: str, variables: Mapping[str, object], scope: str
    ) -> Mapping[str, object]:
        data = self._inner.execute(query, variables, scope)
        if "repository" in data and data["repository"] is None:
            raise RepositoryUnavailable(f"repository not found: {self._repo.full_name}")
        return data


class GraphQLReleaseSource:
    def __init__(self, client: GraphQLClient, logger: RunLogger) -> None:
        self._client = client
        self._logger = logger

    def tags(self, repo: RepoId) -> tuple[Tag, ...]:
        variables = {"owner": repo.owner, "name": repo.name}
        client = _NotFoundGuard(self._client, repo)
        nodes = paginate_connection(client, _TAGS_QUERY, variables, repo.value, _CONNECTION_PATH)
        mapped = tags_from_refs(_readers(nodes))
        for reason in mapped.skipped:
            self._logger.failure(unit=repo.value, reason=reason)
        return mapped.items
