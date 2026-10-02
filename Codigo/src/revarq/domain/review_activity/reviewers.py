"""``n_revisores``: humanos distintos com review ou comentário inline."""

from revarq.domain.models.account import Account
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["count_human_reviewers", "human_reviewer_logins"]


def human_reviewer_logins(pr: PullRequest, bots: BotDetector) -> frozenset[str]:
    """Logins em minúsculas; exclui o autor do PR, bots e contas ghost."""
    accounts = [review.author for review in pr.reviews]
    accounts.extend(comment.author for comment in pr.review_comments)
    author_login = _login(pr.author)
    logins = {_login(account) for account in accounts if bots.is_human(account)}
    return frozenset(login for login in logins if login is not None and login != author_login)


def count_human_reviewers(pr: PullRequest, bots: BotDetector) -> int:
    return len(human_reviewer_logins(pr, bots))


def _login(account: Account | None) -> str | None:
    return None if account is None else account.login.lower()
