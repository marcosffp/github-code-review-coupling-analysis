"""Contagens do funil de um candidato nas janelas do estudo (5.2 a 5.4)."""

from dataclasses import dataclass, fields

from revarq.domain.errors import ContractViolation

__all__ = ["FunnelMeasures"]


@dataclass(frozen=True, slots=True)
class FunnelMeasures:
    """Todas as contagens do funil; as razões saem delas e valem 0.0 sem denominador.

    ``human_authored_prs`` são os PRs de autor humano; ``human_reviewed_prs`` são os desses com
    review ou comentário de um humano diferente do autor; ``inline_commented_prs`` são, entre
    os revisados, os com ao menos um comentário inline. ``median_reviewed_per_window`` e
    ``low_windows`` vêm dos PRs revisados por janela de 30 dias.
    """

    merged_prs: int
    human_authored_prs: int
    human_reviewed_prs: int
    bot_prs: int
    commits_total: int
    commits_without_pr: int
    inline_commented_prs: int
    merge_count: int
    squash_count: int
    unknown_count: int
    median_reviewed_per_window: float
    low_windows: int
    window_count: int

    def __post_init__(self) -> None:
        for field in fields(self):
            if getattr(self, field.name) < 0:
                raise ContractViolation(f"{field.name} must not be negative")
        self._require_consistent()

    def _require_consistent(self) -> None:
        if self.human_reviewed_prs > self.human_authored_prs:
            raise ContractViolation("human_reviewed_prs exceeds human_authored_prs")
        if self.inline_commented_prs > self.human_reviewed_prs:
            raise ContractViolation("inline_commented_prs exceeds human_reviewed_prs")
        if self.commits_without_pr > self.commits_total:
            raise ContractViolation("commits_without_pr exceeds commits_total")
        if self.low_windows > self.window_count:
            raise ContractViolation("low_windows exceeds window_count")

    @property
    def human_review_ratio(self) -> float:
        return _ratio(self.human_reviewed_prs, self.human_authored_prs)

    @property
    def bot_ratio(self) -> float:
        return _ratio(self.bot_prs, self.merged_prs)

    @property
    def commits_without_pr_ratio(self) -> float:
        return _ratio(self.commits_without_pr, self.commits_total)

    @property
    def inline_ratio(self) -> float:
        return _ratio(self.inline_commented_prs, self.human_reviewed_prs)

    @property
    def conforming_merge_ratio(self) -> float:
        return _ratio(self.merge_count + self.squash_count, self.merged_prs)

    @property
    def low_window_fraction(self) -> float:
        return _ratio(self.low_windows, self.window_count)


def _ratio(count: int, total: int) -> float:
    return count / total if total else 0.0
