"""``primeira_revisao_em``: o primeiro sinal de revisão de uma pessoa que não é o autor."""

from datetime import UTC, datetime

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.review_activity.authorship import is_pr_author
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["first_review_at"]


def first_review_at(pr: PullRequest, bots: BotDetector) -> datetime | None:
    """Menor instante entre os reviews e os comentários inline de humanos que não são o autor.

    Bots, contas ghost e o próprio autor (login sem diferenciar maiúsculas) não contam, como
    em ``n_revisores`` e em ``n_iteracoes``. Comentário de conversa não é revisão. Sem nenhum
    sinal, ``None``.
    """
    moments = [(review.author, review.submitted_at) for review in pr.reviews] + [
        (comment.author, comment.created_at) for comment in pr.review_comments
    ]
    counted = [
        moment
        for author, moment in moments
        if bots.is_human(author) and not is_pr_author(pr.author, author)
    ]
    return min(counted, key=lambda moment: moment.astimezone(UTC), default=None)
