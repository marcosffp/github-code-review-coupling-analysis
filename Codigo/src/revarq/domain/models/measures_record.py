"""Linha de ``candidatos_medidas``: as medidas brutas do funil de um candidato, para reuso."""

from dataclasses import dataclass, fields
from typing import Self

from revarq.domain.criteria.funnel_measures import PrMeasures
from revarq.domain.errors import ContractViolation
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.repo_id import RepoId

__all__ = ["MeasuresRecord"]

_PR_FIELDS = tuple(field.name for field in fields(PrMeasures))


@dataclass(frozen=True, slots=True)
class MeasuresRecord:
    """O que a API devolveu de um candidato, sob uma chave de validade.

    ``cache_key`` resume tudo o que, além do repositório, define as medidas (a grade de
    janelas, as listas de bots e agentes de IA e o corte de janela fraca). Só os limiares dos
    critérios ficam de fora: mudá-los muda o veredito, não as medidas. Cada parte é opcional
    porque a avaliação pode parar antes de medi-la: ``window_prs`` (contagem barata), os campos
    de ``PrMeasures`` (todos ou nenhum) e as contagens de commits (as duas ou nenhuma).
    """

    repo_id: RepoId
    cache_key: str
    window_prs: int | None = None
    merged_prs: int | None = None
    human_authored_prs: int | None = None
    human_reviewed_prs: int | None = None
    bot_prs: int | None = None
    inline_commented_prs: int | None = None
    merge_count: int | None = None
    squash_count: int | None = None
    unknown_count: int | None = None
    median_reviewed_per_window: float | None = None
    low_windows: int | None = None
    window_count: int | None = None
    commits_total: int | None = None
    commits_without_pr: int | None = None

    def __post_init__(self) -> None:
        if not self.cache_key:
            raise ContractViolation("cache_key must not be empty")
        pr = [getattr(self, name) is not None for name in _PR_FIELDS]
        if any(pr) and not all(pr):
            raise ContractViolation("PR measures must be all present or all empty")
        if (self.commits_total is None) != (self.commits_without_pr is None):
            raise ContractViolation("commit counts must be both present or both empty")

    @classmethod
    def of(
        cls,
        repo_id: RepoId,
        cache_key: str,
        window_prs: int | None,
        measures: PrMeasures | None,
        commits: CommitCounts | None,
    ) -> Self:
        values: dict[str, int | float | None] = {}
        if measures is not None:
            values.update({name: getattr(measures, name) for name in _PR_FIELDS})
        if commits is not None:
            values.update(
                commits_total=commits.total, commits_without_pr=commits.without_pull_request
            )
        return cls(repo_id, cache_key, window_prs, **values)  # type: ignore[arg-type]

    def pr_measures(self) -> PrMeasures | None:
        if self.merged_prs is None:
            return None
        return PrMeasures(**{name: getattr(self, name) for name in _PR_FIELDS})

    def commit_counts(self) -> CommitCounts | None:
        if self.commits_total is None or self.commits_without_pr is None:
            return None
        return CommitCounts(self.commits_total, self.commits_without_pr)

    def merged_with(self, fresh: Self) -> Self:
        """Este registro completado com o que ``fresh`` mediu a mais (mesma chave)."""
        return type(self).of(
            self.repo_id,
            self.cache_key,
            fresh.window_prs if fresh.window_prs is not None else self.window_prs,
            fresh.pr_measures() or self.pr_measures(),
            fresh.commit_counts() or self.commit_counts(),
        )
