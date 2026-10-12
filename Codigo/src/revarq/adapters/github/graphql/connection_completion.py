"""Complemento das conexões aninhadas de um PR que vieram truncadas."""

from collections.abc import Mapping
from dataclasses import dataclass

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.graphql_pagination import paginate_connection
from revarq.adapters.github.graphql.pull_request_query import (
    CONNECTION_NODE_FIELDS,
    THREAD_COMMENT_FIELDS,
)
from revarq.adapters.github.mapping.json_reader import JsonObject
from revarq.domain.errors import PermanentError

__all__ = ["complete_pull_request"]

_PAGE_SIZE = 100
_PAGE_INFO = "pageInfo { hasNextPage endCursor }"
_PAGED_KEYS = frozenset({"pageInfo", "nodes"})
_PULL_REQUEST = "PullRequest"
_THREAD = "PullRequestReviewThread"


@dataclass(frozen=True)
class _Completer:
    client: GraphQLClient
    scope: str

    def pull_request(self, node: JsonObject) -> JsonObject:
        completed = dict(node)
        for name, fields in CONNECTION_NODE_FIELDS.items():
            connection = node.get(name)
            if isinstance(connection, Mapping):
                completed[name] = self.connection(node, _PULL_REQUEST, name, fields, connection)
            elif name == "files":
                completed[name] = self.connection(
                    node,
                    _PULL_REQUEST,
                    name,
                    fields,
                    {"pageInfo": {"hasNextPage": True}, "nodes": []},
                )
        threads = completed.get("reviewThreads")
        if isinstance(threads, Mapping):
            completed["reviewThreads"] = self.threads(threads)
        return completed

    def threads(self, threads: JsonObject) -> JsonObject:
        nodes = threads.get("nodes")
        if not isinstance(nodes, list):
            return threads
        return {**threads, "nodes": [self.thread(thread) for thread in nodes]}

    def thread(self, thread: object) -> object:
        if not isinstance(thread, Mapping):
            return thread
        comments = thread.get("comments")
        if not isinstance(comments, Mapping):
            return thread
        completed = self.connection(thread, _THREAD, "comments", THREAD_COMMENT_FIELDS, comments)
        return {**thread, "comments": completed}

    def connection(
        self, owner: JsonObject, type_name: str, name: str, fields: str, connection: JsonObject
    ) -> JsonObject:
        where = f"{type_name}.{name}"
        if not _is_truncated(connection, where):
            return connection
        nodes = paginate_connection(
            self.client,
            _document(type_name, name, fields),
            {"id": _node_id(owner, where)},
            self.scope,
            ("node", name),
        )
        extras = {key: value for key, value in connection.items() if key not in _PAGED_KEYS}
        return {
            **extras,
            "pageInfo": {"hasNextPage": False, "endCursor": None},
            "nodes": [dict(item) for item in nodes],
        }


def complete_pull_request(client: GraphQLClient, node: JsonObject, scope: str) -> JsonObject:
    """Devolve uma cópia do nó com todas as páginas das conexões; a entrada não muda.

    Uma conexão truncada é relida do começo (as páginas já vistas são substituídas),
    o que mantém a proteção contra cursor repetido da paginação.
    """
    return _Completer(client, scope).pull_request(node)


def _is_truncated(connection: JsonObject, where: str) -> bool:
    page_info = connection.get("pageInfo")
    if not isinstance(page_info, Mapping):
        raise PermanentError(f"{where}: missing pageInfo")
    has_next = page_info.get("hasNextPage")
    if not isinstance(has_next, bool):
        raise PermanentError(f"{where}: pageInfo.hasNextPage is not a boolean")
    return has_next


def _node_id(owner: JsonObject, where: str) -> str:
    identifier = owner.get("id")
    if not isinstance(identifier, str) or not identifier:
        raise PermanentError(f"{where}: truncated connection but the node has no id")
    return identifier


def _document(type_name: str, name: str, fields: str) -> str:
    return (
        "query($id: ID!, $after: String) { node(id: $id) { "
        f"... on {type_name} {{ {name}(first: {_PAGE_SIZE}, after: $after) "
        f"{{ {_PAGE_INFO} nodes {{ {fields} }} }} }} }}"
    )
