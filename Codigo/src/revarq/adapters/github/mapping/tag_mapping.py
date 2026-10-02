"""Mapeamento dos nós de ``refs(refPrefix: "refs/tags/")`` para ``Tag``."""

from collections.abc import Iterable
from dataclasses import dataclass

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.sha import Sha
from revarq.domain.models.tag import Tag

__all__ = ["MappedItems", "tag_from_ref", "tags_from_refs"]

_COMMIT = "Commit"
_ANNOTATED_TAG = "Tag"


@dataclass(frozen=True, slots=True)
class MappedItems[T]:
    """Itens mapeados mais o motivo legível de cada item descartado, na ordem de entrada."""

    items: tuple[T, ...]
    skipped: tuple[str, ...]


def tag_from_ref(node: JsonReader) -> Tag | str:
    """Devolve a tag ou o motivo do descarte."""
    try:
        name = node.string("name")
    except PermanentError as error:
        return f"tag without readable name: {error}"
    try:
        return _build_tag(name, node.child("target"))
    except (ContractViolation, PermanentError) as error:
        return f"tag {name!r}: {error}"


def tags_from_refs(nodes: Iterable[JsonReader]) -> MappedItems[Tag]:
    tags: list[Tag] = []
    skipped: list[str] = []
    for node in nodes:
        result = tag_from_ref(node)
        if isinstance(result, str):
            skipped.append(result)
        else:
            tags.append(result)
    return MappedItems(items=tuple(tags), skipped=tuple(skipped))


def _build_tag(name: str, target: JsonReader) -> Tag:
    commit = _commit_behind(target)
    return Tag(
        name=name,
        commit_sha=Sha(commit.string("oid")),
        committed_at=commit.datetime("committedDate"),
    )


def _commit_behind(target: JsonReader) -> JsonReader:
    if target.string("__typename") == _ANNOTATED_TAG:
        target = target.child("target")
    kind = target.string("__typename")
    if kind != _COMMIT:
        raise PermanentError(f"target is a {kind}, not a commit")
    return target
