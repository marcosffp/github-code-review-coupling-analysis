"""``n_comentarios`` (D3): comentários inline, reviews com texto e comentários da conversa."""

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.bot_detector import BotDetector

__all__ = ["count_comments"]


def count_comments(pr: PullRequest, bots: BotDetector) -> int:
    """Conta tudo o que não for de bot; autor e contas ghost contam."""
    inline = sum(1 for comment in pr.review_comments if not bots.is_bot(comment.author))
    texted = sum(1 for review in pr.reviews if review.has_text and not bots.is_bot(review.author))
    conversation = sum(1 for comment in pr.conversation_comments if not bots.is_bot(comment.author))
    return inline + texted + conversation
