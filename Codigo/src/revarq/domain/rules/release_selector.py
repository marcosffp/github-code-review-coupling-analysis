"""Escolhe as N releases estáveis mais recentes como R0..R(N-1) (5.2)."""

import re
from collections.abc import Sequence
from datetime import UTC, datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.tag import Tag
from revarq.domain.rules.stable_tag_policy import StableTagPolicy

__all__ = ["ReleaseSelector"]

_RUNS = re.compile(r"\d+|\D+")

type _NameKey = tuple[tuple[tuple[int, int, str], ...], str]


class ReleaseSelector:
    def __init__(self, policy: StableTagPolicy, count: int) -> None:
        if count < 1:
            raise ContractViolation(f"release count must be at least 1, got {count}")
        self._policy = policy
        self._count = count

    def select(self, repo_id: RepoId, tags: Sequence[Tag]) -> tuple[ReleaseRecord, ...]:
        stable = [tag for tag in tags if self._policy.is_stable(tag.name)]
        ordered = sorted(_one_tag_per_commit(stable), key=_chronological_key)
        newest = ordered[-self._count :]
        return tuple(_to_record(repo_id, position, tag) for position, tag in enumerate(newest))


def _natural_key(name: str) -> _NameKey:
    """Chave de ordem natural: trechos numéricos comparados como inteiros (v1.10 > v1.9).

    Cada trecho vira ``(1, número, "")`` ou ``(0, 0, texto)``; o nome cru desempata de forma
    determinística nomes que só diferem em zeros à esquerda.
    """
    runs = [(1, int(run), "") if run.isdigit() else (0, 0, run) for run in _RUNS.findall(name)]
    return (tuple(runs), name)


def _chronological_key(tag: Tag) -> tuple[datetime, _NameKey]:
    return (tag.committed_at.astimezone(UTC), _natural_key(tag.name))


def _one_tag_per_commit(tags: Sequence[Tag]) -> list[Tag]:
    greatest: dict[str, Tag] = {}
    for tag in tags:
        current = greatest.get(tag.commit_sha.value)
        if current is None or _natural_key(tag.name) > _natural_key(current.name):
            greatest[tag.commit_sha.value] = tag
    return list(greatest.values())


def _to_record(repo_id: RepoId, position: int, tag: Tag) -> ReleaseRecord:
    return ReleaseRecord(
        repo_id, ReleaseIndex(position), tag.name, tag.commit_sha, tag.committed_at
    )
