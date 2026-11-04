"""Autor humano e review humano válido (documento v1.3, seção 6.2)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.account import Account
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.review import Review
from revarq.domain.models.review_state import ReviewState
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["ReviewSplit", "is_human_author", "is_other_human", "split_reviews"]

_ALWAYS_COUNT = frozenset({ReviewState.APPROVED, ReviewState.CHANGES_REQUESTED})


def is_human_author(pr: PullRequest, bots: BotDetector, ai_agents: AiAgentDetector) -> bool:
    """Humano: nem bot, nem agente de IA, nem ``ghost`` (conta apagada)."""
    author = pr.author
    return (
        author is not None
        and author.login.lower() != "ghost"
        and not bots.is_bot(author)
        and not ai_agents.is_ai_agent(author)
    )


@dataclass(frozen=True, slots=True)
class ReviewSplit:
    """Os reviews de um PR: os que valem e os pós-merge, gravados à parte e fora de métrica."""

    valid: tuple[Review, ...]
    post_merge: tuple[Review, ...]


def split_reviews(
    pr: PullRequest, bots: BotDetector, ai_agents: AiAgentDetector, cutoff: datetime
) -> ReviewSplit:
    """Review humano válido: de humano diferente do autor, com ``submittedAt <= mergedAt`` e
    antes do corte. ``APPROVED`` e ``CHANGES_REQUESTED`` sempre contam; ``COMMENTED`` conta com
    corpo não vazio ou ao menos um comentário inline; ``DISMISSED`` e ``PENDING`` não contam.
    """
    valid: list[Review] = []
    post_merge: list[Review] = []
    for review in pr.reviews:
        if not is_other_human(review.author, pr, bots, ai_agents) or not _counts(review, pr):
            continue
        if review.submitted_at >= cutoff:
            continue
        if pr.merged_at is not None and review.submitted_at > pr.merged_at:
            post_merge.append(review)
        else:
            valid.append(review)
    return ReviewSplit(tuple(valid), tuple(post_merge))


def is_other_human(
    who: Account | None, pr: PullRequest, bots: BotDetector, ai_agents: AiAgentDetector
) -> bool:
    if who is None or who.login.lower() == "ghost":
        return False
    if bots.is_bot(who) or ai_agents.is_ai_agent(who):
        return False
    return pr.author is None or who.login.lower() != pr.author.login.lower()


def _counts(review: Review, pr: PullRequest) -> bool:
    if review.state in _ALWAYS_COUNT:
        return True
    if review.state is not ReviewState.COMMENTED:
        return False
    if review.has_text:
        return True
    return review.id is not None and _has_inline(review.id, pr.review_comments)


def _has_inline(review_id: str, comments: Sequence[object]) -> bool:
    return any(getattr(comment, "review_id", None) == review_id for comment in comments)
