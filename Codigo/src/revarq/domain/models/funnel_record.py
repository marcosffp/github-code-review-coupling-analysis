"""Linha de ``candidatos_funil``: as contagens do funil de um candidato, aceito ou rejeitado."""

from dataclasses import dataclass, fields
from typing import Any, Self

from revarq.domain.criteria.funnel_measures import PrMeasures
from revarq.domain.errors import ContractViolation
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["FunnelRecord"]


_COMMIT_FIELDS = ("commits_total", "commits_without_pr")
_PR_FIELDS = (
    "merged_prs",
    "human_authored_prs",
    "human_reviewed_prs",
    "bot_prs",
    "inline_commented_prs",
    "merge_count",
    "squash_count",
    "unknown_count",
    "median_reviewed_per_window",
    "low_windows",
    "window_count",
)


@dataclass(frozen=True, slots=True)
class FunnelRecord:
    """Campos vazios quando a avaliação parou antes de calculá-los (um rejeitado cedo).

    ``window_prs`` é a contagem barata de PRs integrados na janela. As contagens que vêm dos
    PRs (``PrMeasures``) ficam vazias juntas; as de commits (``CommitCounts``), medidas só
    quando o critério R3 é alcançado, também ficam vazias juntas, à parte das dos PRs.
    """

    repo_id: RepoId
    language: Language
    window_prs: int | None = None
    merged_prs: int | None = None
    human_authored_prs: int | None = None
    human_reviewed_prs: int | None = None
    bot_prs: int | None = None
    commits_total: int | None = None
    commits_without_pr: int | None = None
    inline_commented_prs: int | None = None
    merge_count: int | None = None
    squash_count: int | None = None
    unknown_count: int | None = None
    median_reviewed_per_window: float | None = None
    low_windows: int | None = None
    window_count: int | None = None

    def __post_init__(self) -> None:
        for group in (_PR_FIELDS, _COMMIT_FIELDS):
            measured = [getattr(self, name) is not None for name in group]
            if any(measured) and not all(measured):
                raise ContractViolation(f"funnel measures {group} must be all present or all empty")

    @classmethod
    def of(
        cls,
        repo_id: RepoId,
        language: Language,
        window_prs: int | None,
        measures: PrMeasures | None,
        commits: CommitCounts | None = None,
    ) -> Self:
        values: dict[str, Any] = {}
        if measures is not None:
            values.update({f.name: getattr(measures, f.name) for f in fields(measures)})
        if commits is not None:
            values.update(
                commits_total=commits.total, commits_without_pr=commits.without_pull_request
            )
        return cls(repo_id, language, window_prs, **values)
