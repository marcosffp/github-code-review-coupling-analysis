"""Consulta de busca de PRs integrados e leitura de uma página de resultados."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.mapping.json_reader import JsonObject
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import to_utc_iso

__all__ = [
    "CONNECTION_NODE_FIELDS",
    "PULL_REQUEST_FIELDS",
    "THREAD_COMMENT_FIELDS",
    "PullRequestSearchPage",
    "fetch_issue_count",
    "fetch_search_page",
    "search_query",
]

_PAGE_INFO: Final = "pageInfo { hasNextPage endCursor }"
_ACTOR: Final = "author { __typename login }"

THREAD_COMMENT_FIELDS: Final = f"{_ACTOR} createdAt path"
"""Seleção dos comentários de uma thread de revisão."""

CONNECTION_NODE_FIELDS: Final[Mapping[str, str]] = {
    "labels": "name",
    "reviews": f"{_ACTOR} submittedAt body",
    "reviewThreads": (
        f"id path comments(first: 20) {{ {_PAGE_INFO} nodes {{ {THREAD_COMMENT_FIELDS} }} }}"
    ),
    "comments": f"{_ACTOR} createdAt",
    "commits": "commit { oid committedDate }",
    "files": "path additions deletions",
}
"""Seleção dos nós de cada conexão aninhada de um PR (reusada no complemento)."""

_FIRST: Final[Mapping[str, int]] = {
    "labels": 20,
    "reviews": 50,
    "reviewThreads": 50,
    "comments": 50,
    "commits": 100,
    "files": 100,
}


def _connection(name: str) -> str:
    return (
        f"{name}(first: {_FIRST[name]}) "
        f"{{ {_PAGE_INFO} nodes {{ {CONNECTION_NODE_FIELDS[name]} }} }}"
    )


PULL_REQUEST_FIELDS: Final = " ".join(
    [
        "id number title",
        _ACTOR,
        "createdAt mergedAt baseRefName",
        "mergeCommit { oid parents(first: 1) { nodes { oid } } }",
        *(_connection(name) for name in CONNECTION_NODE_FIELDS),
    ]
)

_SEARCH_DOCUMENT: Final = (
    "query($query: String!, $first: Int!, $after: String) { "
    "search(query: $query, type: ISSUE, first: $first, after: $after) { "
    f"issueCount {_PAGE_INFO} nodes {{ ... on PullRequest {{ {PULL_REQUEST_FIELDS} }} }} }} }}"
)


_COUNT_DOCUMENT: Final = (
    "query($q: String!) { search(query: $q, type: ISSUE, first: 1) { issueCount } }"
)


@dataclass(frozen=True)
class PullRequestSearchPage:
    issue_count: int
    nodes: tuple[JsonObject, ...]
    end_cursor: str | None


def search_query(repo: RepoId, base_branch: str, start: datetime, end: datetime) -> str:
    if '"' in base_branch:
        raise ContractViolation(f"invalid branch name for a search query: {base_branch!r}")
    return (
        f'repo:{repo.full_name} is:pr is:merged base:"{base_branch}" '
        f"merged:{to_utc_iso(start)}..{to_utc_iso(end)}"
    )


def fetch_issue_count(client: GraphQLClient, query: str, scope: str) -> int:
    """Número de resultados da busca, sem trazer nenhum PR."""
    data = client.execute(_COUNT_DOCUMENT, {"q": query}, scope)
    return _issue_count(_object(data.get("search"), "search"))


def fetch_search_page(
    client: GraphQLClient, query: str, page_size: int, after: str | None, scope: str
) -> PullRequestSearchPage:
    data = client.execute(
        _SEARCH_DOCUMENT, {"query": query, "first": page_size, "after": after}, scope
    )
    search = _object(data.get("search"), "search")
    return PullRequestSearchPage(
        issue_count=_issue_count(search),
        nodes=_nodes(search),
        end_cursor=_end_cursor(search),
    )


def _object(value: object, where: str) -> JsonObject:
    if not isinstance(value, dict):
        raise PermanentError(f"expected an object at {where}")
    return value


def _issue_count(search: JsonObject) -> int:
    count = search.get("issueCount")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise PermanentError("expected a non-negative integer at search.issueCount")
    return count


def _nodes(search: JsonObject) -> tuple[JsonObject, ...]:
    nodes = search.get("nodes")
    if not isinstance(nodes, list) or not all(isinstance(node, dict) for node in nodes):
        raise PermanentError("expected a list of objects at search.nodes")
    return tuple(nodes)


def _end_cursor(search: JsonObject) -> str | None:
    page_info = _object(search.get("pageInfo"), "search.pageInfo")
    has_next = page_info.get("hasNextPage")
    if not isinstance(has_next, bool):
        raise PermanentError("expected a boolean at search.pageInfo.hasNextPage")
    if not has_next:
        return None
    cursor = page_info.get("endCursor")
    if not isinstance(cursor, str) or not cursor:
        raise PermanentError("missing endCursor at search.pageInfo while hasNextPage is true")
    return cursor
