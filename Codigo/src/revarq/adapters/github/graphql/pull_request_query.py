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
    "NODE_LIMIT",
    "PULL_REQUEST_FIELDS",
    "THREAD_COMMENT_FIELDS",
    "PullRequestSearchPage",
    "estimated_node_count",
    "fetch_issue_count",
    "fetch_search_page",
    "nodes_per_pull_request",
    "search_query",
]

_PAGE_INFO: Final = "pageInfo { hasNextPage endCursor }"
_ACTOR: Final = "author { __typename login }"
_ASSOCIATION: Final = "authorAssociation"

THREAD_COMMENT_FIELDS: Final = (
    f"id {_ACTOR} {_ASSOCIATION} body createdAt path line "
    "replyTo { id } pullRequestReview { id }"
)
"""Seleção dos comentários de uma thread de revisão (com texto, ids e ligações)."""

_THREAD_COMMENTS_FIRST: Final = 20
_PARENTS_FIRST: Final = 100
_TIMELINE_FIRST: Final = 1

CONNECTION_NODE_FIELDS: Final[Mapping[str, str]] = {
    "labels": "name",
    "reviews": f"id {_ACTOR} {_ASSOCIATION} state body submittedAt commit {{ oid }}",
    "reviewThreads": (
        "id path isResolved isOutdated resolvedBy { login } "
        f"comments(first: {_THREAD_COMMENTS_FIRST}) "
        f"{{ {_PAGE_INFO} nodes {{ {THREAD_COMMENT_FIELDS} }} }}"
    ),
    "comments": f"id {_ACTOR} {_ASSOCIATION} body createdAt",
    "commits": "commit { oid committedDate author { user { login } } }",
    "files": "path additions deletions changeType",
}
"""Seleção dos nós de cada conexão aninhada de um PR (reusada no complemento)."""

_FIRST: Final[Mapping[str, int]] = {
    "labels": 20,
    "reviews": 50,
    "reviewThreads": 50,
    "comments": 50,
    "commits": 100,
}

_WITH_TOTAL_COUNT: Final = frozenset({"commits"})

NODE_LIMIT: Final = 500_000
"""Limite de nós por chamada do GraphQL do GitHub."""


def _connection(name: str) -> str:
    total = "totalCount " if name in _WITH_TOTAL_COUNT else ""
    return (
        f"{name}(first: {_FIRST[name]}) "
        f"{{ {total}{_PAGE_INFO} nodes {{ {CONNECTION_NODE_FIELDS[name]} }} }}"
    )


def _timeline(alias: str, item_type: str, event: str) -> str:
    return (
        f"{alias}: timelineItems(first: {_TIMELINE_FIRST}, itemTypes: [{item_type}]) "
        f"{{ nodes {{ ... on {event} {{ createdAt }} }} }}"
    )


_MERGE_COMMIT: Final = (
    "mergeCommit { oid messageHeadline "
    f"parents(first: {_PARENTS_FIRST}) {{ totalCount nodes {{ oid }} }} }}"
)

PULL_REQUEST_FIELDS: Final = " ".join(
    [
        "id number title additions deletions changedFiles isDraft",
        _ACTOR,
        _ASSOCIATION,
        "mergedBy { login }",
        "createdAt mergedAt baseRefName",
        _MERGE_COMMIT,
        _timeline("readyForReviewEvents", "READY_FOR_REVIEW_EVENT", "ReadyForReviewEvent"),
        _timeline("convertToDraftEvents", "CONVERT_TO_DRAFT_EVENT", "ConvertToDraftEvent"),
        *(_connection(name) for name in CONNECTION_NODE_FIELDS if name != "files"),
    ]
)


def nodes_per_pull_request() -> int:
    """Nós que a consulta pode pedir por PR, no pior caso (todas as conexões cheias).

    O GitHub conta cada conexão como ``first`` multiplicado pelos ``first`` dos ancestrais:
    o PR (1), as seis conexões, os comentários de cada thread (50 x 20), os pais do merge
    commit e os dois eventos da linha do tempo. Com os tamanhos atuais: 1 + 370 + 1000 +
    100 + 2 = 1473.
    """
    connections = sum(_FIRST.values())
    thread_comments = _FIRST["reviewThreads"] * _THREAD_COMMENTS_FIRST
    return 1 + connections + thread_comments + _PARENTS_FIRST + 2 * _TIMELINE_FIRST


def estimated_node_count(page_size: int) -> int:
    """Nós de uma página de busca com ``page_size`` PRs (o pior caso, para checar o limite).

    25 PRs custam 36.825 nós e 100 PRs (o máximo da configuração) custam 147.300, ambos
    bem abaixo de ``NODE_LIMIT``. Conexões que estouram o tamanho são completadas por
    consultas à parte, de um nó por vez.
    """
    return page_size * nodes_per_pull_request()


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
