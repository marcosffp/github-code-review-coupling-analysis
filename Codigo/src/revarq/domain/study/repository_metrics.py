"""Métricas do repositório no período inteiro (v1.3, 6.3): DR, TI, AR e NR."""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.study.calendar import StudyCalendar
from revarq.domain.study.reviews import is_human_author, split_reviews

__all__ = ["RepositoryMetrics", "repository_metrics"]

_SECONDS_PER_HOUR = 3600.0


@dataclass(frozen=True, slots=True)
class RepositoryMetrics:
    """``None`` é ``NA``: o denominador é zero e a métrica não se define (nunca vira 0).

    ``human_prs`` são os PRs mesclados de autor humano no período; ``reviewed_prs`` os que têm
    ao menos um review válido.
    """

    human_prs: int
    reviewed_prs: int
    dr: float | None
    ti_hours: float | None
    ar: float | None
    nr: int


def repository_metrics(
    prs: Sequence[PullRequest],
    bots: BotDetector,
    ai_agents: AiAgentDetector,
    calendar: StudyCalendar,
) -> RepositoryMetrics:
    """DR = revisados ÷ mesclados humanos; TI = mediana, em horas, até o primeiro review válido;
    AR = reviews válidos ÷ PRs revisados (cada submissão conta); NR = revisores humanos distintos.

    A população principal exclui PRs de bot e de agente de IA. Um PR entra no período por
    ``mergedAt`` em ``[início, corte)``; um PR mesclado depois do corte conta como não mesclado.
    """
    humans = [pr for pr in prs if _in_period(pr, calendar) and is_human_author(pr, bots, ai_agents)]
    first_review: list[float] = []
    review_count = 0
    reviewers: set[str] = set()
    reviewed = 0
    for pr in humans:
        valid = split_reviews(pr, bots, ai_agents, calendar.cutoff).valid
        if not valid:
            continue
        reviewed += 1
        review_count += len(valid)
        earliest = min(review.submitted_at for review in valid)
        first_review.append((earliest - pr.created_at).total_seconds() / _SECONDS_PER_HOUR)
        reviewers.update(r.author.login.lower() for r in valid if r.author is not None)
    return RepositoryMetrics(
        human_prs=len(humans),
        reviewed_prs=reviewed,
        dr=reviewed / len(humans) if humans else None,
        ti_hours=float(median(first_review)) if first_review else None,
        ar=review_count / reviewed if reviewed else None,
        nr=len(reviewers),
    )


def _in_period(pr: PullRequest, calendar: StudyCalendar) -> bool:
    return pr.merged_at is not None and calendar.start <= pr.merged_at < calendar.cutoff
