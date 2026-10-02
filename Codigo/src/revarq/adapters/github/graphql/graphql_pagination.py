"""Paginação de conexões Relay do GraphQL pelo cursor."""

from collections.abc import Iterator, Mapping, Sequence

from revarq.adapters.github.graphql.graphql_executor import GraphQLExecutor
from revarq.domain.errors import ContractViolation, PermanentError

__all__ = ["paginate_connection"]


def _child(container: Mapping[str, object], key: str, where: str) -> Mapping[str, object]:
    value = container.get(key)
    if not isinstance(value, dict):
        raise PermanentError(f"expected an object at {where}")
    return value


def _locate(data: Mapping[str, object], path: Sequence[str]) -> Mapping[str, object]:
    current = data
    for depth, key in enumerate(path):
        current = _child(current, key, ".".join(path[: depth + 1]))
    return current


def _nodes(connection: Mapping[str, object], where: str) -> list[Mapping[str, object]]:
    nodes = connection.get("nodes")
    if not isinstance(nodes, list) or not all(isinstance(node, dict) for node in nodes):
        raise PermanentError(f"expected a list of objects at {where}.nodes")
    return nodes


def _next_cursor(connection: Mapping[str, object], where: str) -> str | None:
    page_info = _child(connection, "pageInfo", f"{where}.pageInfo")
    has_next = page_info.get("hasNextPage")
    if not isinstance(has_next, bool):
        raise PermanentError(f"expected a boolean at {where}.pageInfo.hasNextPage")
    if not has_next:
        return None
    cursor = page_info.get("endCursor")
    if not isinstance(cursor, str) or not cursor:
        raise PermanentError(f"missing endCursor at {where}.pageInfo while hasNextPage is true")
    return cursor


def paginate_connection(
    client: GraphQLExecutor,
    query: str,
    variables: Mapping[str, object],
    scope: str,
    connection_path: Sequence[str],
) -> Iterator[Mapping[str, object]]:
    if not connection_path:
        raise ContractViolation("connection_path must not be empty")
    return _pages(client, query, variables, scope, tuple(connection_path))


def _pages(
    client: GraphQLExecutor,
    query: str,
    variables: Mapping[str, object],
    scope: str,
    path: tuple[str, ...],
) -> Iterator[Mapping[str, object]]:
    where = ".".join(path)
    cursor: str | None = None
    seen: set[str] = set()
    while True:
        data = client.execute(query, {**variables, "after": cursor}, scope)
        connection = _locate(data, path)
        yield from _nodes(connection, where)
        cursor = _next_cursor(connection, where)
        if cursor is None:
            return
        if cursor in seen:
            raise PermanentError(f"cursor repeated at {where}; pagination is not advancing")
        seen.add(cursor)
