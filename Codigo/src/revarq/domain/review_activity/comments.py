"""``n_comentarios`` (L5 do protocolo): comentários de revisores humanos, sem o autor do PR."""

from revarq.domain.models.account import Account
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.review_activity.authorship import is_pr_author
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["count_comments"]


def count_comments(pr: PullRequest, bots: BotDetector) -> int:
    """Conta comentários inline e de conversa de humanos que não são o autor do PR.

    No piloto, 34,9% dos comentários contados eram do próprio autor (respostas aos revisores),
    o que inflava o DR de PRs sem nenhuma revisão. Agora ficam de fora o autor (login comparado
    sem diferenciar maiúsculas), bots e contas ghost (apagadas), como já ocorre em NR, AR e no
    início do TI. O texto de um review não é comentário: fica fora do DR.
    """
    accounts = [comment.author for comment in pr.review_comments]
    accounts.extend(comment.author for comment in pr.conversation_comments)
    return sum(1 for account in accounts if _counts(pr.author, account, bots))


def _counts(author: Account | None, account: Account | None, bots: BotDetector) -> bool:
    return bots.is_human(account) and not is_pr_author(author, account)
