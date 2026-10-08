"""Leitura tolerante dos campos ricos de um PR, e as regras de instante e de truncamento."""

from datetime import datetime
from enum import StrEnum

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.errors import PermanentError

__all__ = [
    "optional_integer",
    "optional_login",
    "optional_text",
    "ready_for_review_at",
    "require_enum",
    "thread_comment_nodes",
    "truncated",
]

_PULL_REQUEST_CONNECTIONS = ("labels", "reviews", "reviewThreads", "comments", "commits", "files")


def optional_text(node: JsonReader, key: str) -> str | None:
    """Texto de ``key``; ``None`` se a chave não veio ou é ``null``."""
    return node.optional_string(key) if node.has(key) else None


def optional_integer(node: JsonReader, key: str) -> int | None:
    return node.optional_integer(key) if node.has(key) else None


def optional_login(node: JsonReader, key: str) -> str | None:
    """Login do objeto ``key`` (``{ login }``); ``None`` se ausente ou ``null``."""
    child = node.optional_child(key) if node.has(key) else None
    return None if child is None else child.string("login")


def require_enum[E: StrEnum](enum: type[E], raw: str, where: str) -> E:
    try:
        return enum(raw)
    except ValueError as error:
        raise PermanentError(f"{where}: unknown value {raw!r}") from error


def thread_comment_nodes(thread: JsonReader) -> tuple[JsonReader, ...]:
    comments = thread.optional_child("comments")
    if comments is None:
        raise PermanentError(f"{thread.path}.comments: connection is null")
    return comments.children("nodes")


def ready_for_review_at(node: JsonReader, created_at: datetime) -> datetime | None:
    """Instante em que o PR ficou pronto para revisão (protocolo 6.4).

    Sem o campo ``isDraft`` no nó, não há como saber: ``None``. Regra, com ``R`` o primeiro
    evento ``READY_FOR_REVIEW`` e ``D`` o primeiro ``CONVERT_TO_DRAFT``:

    * ``R`` existe e ``D`` não vem antes dele: ``R`` (o PR nasceu rascunho);
    * ``R`` existe e ``D`` vem antes: ``created_at`` (nasceu pronto, virou rascunho, voltou);
    * só ``D`` existe: ``created_at`` (nasceu pronto e voltou a ser rascunho);
    * nenhum evento: ``created_at`` se o PR não é rascunho, ``None`` se ainda é.
    """
    if not node.has("isDraft"):
        return None
    ready = _first_event(node, "readyForReviewEvents")
    drafted = _first_event(node, "convertToDraftEvents")
    if ready is not None and (drafted is None or drafted > ready):
        return ready
    if ready is not None or drafted is not None:
        return created_at
    return None if node.boolean("isDraft") else created_at


def _first_event(node: JsonReader, key: str) -> datetime | None:
    events = node.optional_child(key) if node.has(key) else None
    if events is None:
        return None
    nodes = events.children("nodes")
    return nodes[0].datetime("createdAt") if nodes else None


def truncated(node: JsonReader) -> bool:
    """``True`` se alguma conexão do PR ficou incompleta (G7: nunca sem marcação)."""
    return (
        _has_next_page(node)
        or _count_exceeds_nodes(node, "commits")
        or _file_count_exceeds_nodes(node)
        or _parents_exceed_nodes(node)
    )


def _has_next_page(node: JsonReader) -> bool:
    for name in _PULL_REQUEST_CONNECTIONS:
        connection = node.optional_child(name)
        if connection is None:
            continue
        if _connection_has_next(connection):
            return True
        if name == "reviewThreads" and _any_thread_has_next(connection):
            return True
    return False


def _connection_has_next(connection: JsonReader) -> bool:
    page_info = connection.optional_child("pageInfo") if connection.has("pageInfo") else None
    return page_info is not None and page_info.boolean("hasNextPage")


def _any_thread_has_next(threads: JsonReader) -> bool:
    for thread in threads.children("nodes"):
        comments = thread.optional_child("comments")
        if comments is not None and _connection_has_next(comments):
            return True
    return False


def _count_exceeds_nodes(node: JsonReader, name: str) -> bool:
    connection = node.optional_child(name)
    if connection is None:
        return False
    total = optional_integer(connection, "totalCount")
    return total is not None and total > len(connection.children("nodes"))


def _file_count_exceeds_nodes(node: JsonReader) -> bool:
    total = optional_integer(node, "changedFiles")
    files = node.optional_child("files")
    return total is not None and files is not None and total > len(files.children("nodes"))


def _parents_exceed_nodes(node: JsonReader) -> bool:
    merge_commit = node.optional_child("mergeCommit")
    return merge_commit is not None and _count_exceeds_nodes(merge_commit, "parents")
