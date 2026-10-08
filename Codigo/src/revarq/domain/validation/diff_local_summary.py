"""Resumos do gate da extração local ao diff: por linguagem (G5, G6) e por repositório (G2)."""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from revarq.domain.models.diff_local_record import DiffLocalRecord, DiffLocalStatus
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.rules.merge_method import MergeMethod

__all__ = [
    "LanguageSummary",
    "RepositorySummary",
    "language_summaries",
    "repository_summaries",
]

_PLACES = 4


@dataclass(frozen=True, slots=True)
class LanguageSummary:
    """Linhas sorteadas de uma linguagem, a concordância e o que caiu fora do diff.

    ``mean_agreement`` e ``min_agreement`` são ``None`` quando nenhum PR foi medido. As contagens
    de método de merge vêm de todas as linhas, medidas ou não, na ordem do enum.
    """

    language: Language
    sampled: int
    measured: int
    failed: int
    mean_agreement: float | None
    min_agreement: float | None
    pull_requests_outside_diff: int
    edges_outside_diff: int
    merge_methods: tuple[tuple[MergeMethod, int], ...]


@dataclass(frozen=True, slots=True)
class RepositorySummary:
    """PRs medidos de um repositório e quantos têm a lista do diff igual à do PR (G2)."""

    repo_id: RepoId
    language: Language
    measured: int
    list_matches: int
    merge_methods: tuple[tuple[MergeMethod, int], ...]

    @property
    def list_agreement(self) -> float | None:
        return round(self.list_matches / self.measured, _PLACES) if self.measured else None


def language_summaries(rows: Iterable[DiffLocalRecord]) -> list[LanguageSummary]:
    """Um resumo por linguagem presente, ordenado pelo nome da linguagem."""
    by_language: dict[Language, list[DiffLocalRecord]] = {}
    for row in rows:
        by_language.setdefault(row.language, []).append(row)
    return [_language_summary(language, by_language[language]) for language in sorted(by_language)]


def repository_summaries(rows: Iterable[DiffLocalRecord]) -> list[RepositorySummary]:
    """Um resumo por repositório presente, ordenado pelo identificador."""
    by_repo: dict[RepoId, list[DiffLocalRecord]] = {}
    for row in rows:
        by_repo.setdefault(row.repo_id, []).append(row)
    return [_repository_summary(repo, by_repo[repo]) for repo in sorted(by_repo, key=_repo_key)]


def _repo_key(repo: RepoId) -> str:
    return repo.value


def _measured(rows: Sequence[DiffLocalRecord]) -> list[DiffLocalRecord]:
    return [row for row in rows if row.status is DiffLocalStatus.OK]


def _language_summary(language: Language, rows: list[DiffLocalRecord]) -> LanguageSummary:
    measured = _measured(rows)
    agreements = [row.agreement for row in measured if row.agreement is not None]
    outside = [row.outside_diff_edges or 0 for row in measured]
    return LanguageSummary(
        language=language,
        sampled=len(rows),
        measured=len(measured),
        failed=len(rows) - len(measured),
        mean_agreement=round(sum(agreements) / len(agreements), _PLACES) if agreements else None,
        min_agreement=min(agreements) if agreements else None,
        pull_requests_outside_diff=sum(1 for count in outside if count > 0),
        edges_outside_diff=sum(outside),
        merge_methods=_merge_methods(rows),
    )


def _repository_summary(repo: RepoId, rows: list[DiffLocalRecord]) -> RepositorySummary:
    measured = _measured(rows)
    return RepositorySummary(
        repo_id=repo,
        language=rows[0].language,
        measured=len(measured),
        list_matches=sum(1 for row in measured if row.file_list_matches),
        merge_methods=_merge_methods(rows),
    )


def _merge_methods(rows: Iterable[DiffLocalRecord]) -> tuple[tuple[MergeMethod, int], ...]:
    counts = Counter(row.merge_method for row in rows)
    return tuple((method, counts.get(method, 0)) for method in MergeMethod)
