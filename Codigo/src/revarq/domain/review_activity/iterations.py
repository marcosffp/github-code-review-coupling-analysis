"""``n_iteracoes`` (D4): commits posteriores ao primeiro review humano."""

from datetime import UTC, datetime

from revarq.domain.models.account import Account
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["count_iterations"]


def count_iterations(pr: PullRequest, bots: BotDetector) -> int:
    """Conta commits estritamente depois do primeiro review humano; sem review dá 0.

    Decisão: o review que inicia a contagem é o primeiro de um humano que não seja o autor do
    PR (login comparado sem diferenciar maiúsculas, como em ``n_revisores``); reviews do
    próprio autor, de bots e de contas ghost não contam.

    A comparação usa ``PullRequestCommit.committed_at``. Um rebase depois do review reescreve
    essa data, então todos os commits refeitos contam como iteração (viés conhecido e aceito).
    """
    first_review = _first_reviewer_time(pr, bots)
    if first_review is None:
        return 0
    return sum(1 for commit in pr.commits if commit.committed_at.astimezone(UTC) > first_review)


def _first_reviewer_time(pr: PullRequest, bots: BotDetector) -> datetime | None:
    times = [
        review.submitted_at.astimezone(UTC)
        for review in pr.reviews
        if bots.is_human(review.author) and not _is_author(pr.author, review.author)
    ]
    return min(times, default=None)


def _is_author(author: Account | None, account: Account | None) -> bool:
    if author is None or account is None:
        return False
    return author.login.lower() == account.login.lower()
