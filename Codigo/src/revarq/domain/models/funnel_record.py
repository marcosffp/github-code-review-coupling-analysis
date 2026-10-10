"""Linha de ``candidatos_funil``: as contagens do funil de um candidato, aceito ou rejeitado."""

from dataclasses import dataclass, fields
from typing import Self

from revarq.domain.criteria.funnel_measures import FunnelMeasures
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["FunnelRecord"]


@dataclass(frozen=True, slots=True)
class FunnelRecord:
    """Campos vazios quando a avaliação parou antes de calculá-los (um rejeitado cedo).

    ``window_prs`` é a contagem barata de PRs integrados na janela; os demais vêm de
    ``FunnelMeasures`` e ficam vazios juntos.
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
        measured = [getattr(self, field.name) is not None for field in fields(self)[3:]]
        if any(measured) and not all(measured):
            raise ContractViolation("funnel measures must be all present or all empty")

    @classmethod
    def of(
        cls,
        repo_id: RepoId,
        language: Language,
        window_prs: int | None,
        measures: FunnelMeasures | None,
    ) -> Self:
        if measures is None:
            return cls(repo_id, language, window_prs)
        values = {field.name: getattr(measures, field.name) for field in fields(measures)}
        return cls(repo_id, language, window_prs, **values)
