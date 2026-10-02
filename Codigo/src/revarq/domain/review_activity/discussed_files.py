"""``arquivos_discutidos``: arquivos do PR com comentário inline humano."""

from revarq.domain.models.account import Account
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["count_discussed_files"]


def count_discussed_files(pr: PullRequest, bots: BotDetector) -> int:
    """Caminhos distintos comentados por humanos que também estão entre os arquivos do PR.

    Decisão: comentários inline do próprio autor do PR (login comparado sem diferenciar
    maiúsculas, como em ``n_revisores``), de bots e de contas ghost são ignorados, assim como
    caminhos fora dos arquivos alterados.
    """
    changed = {file.path for file in pr.files}
    commented = {
        comment.path
        for comment in pr.review_comments
        if bots.is_human(comment.author) and not _is_author(pr.author, comment.author)
    }
    return len(commented & changed)


def _is_author(author: Account | None, account: Account | None) -> bool:
    if author is None or account is None:
        return False
    return author.login.lower() == account.login.lower()
