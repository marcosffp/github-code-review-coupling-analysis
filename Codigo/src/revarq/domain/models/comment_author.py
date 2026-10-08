"""Regra comum aos registros de comentário: quem conta como comentarista humano não-autor."""

from revarq.domain.models.pull_request_record import GHOST_LOGIN

__all__ = ["counts_as_human_comment"]


def counts_as_human_comment(login: str, *, is_bot: bool, is_pr_author: bool) -> bool:
    """Verdadeiro se o comentário entra em ``n_comentarios``: não é de bot, de conta apagada
    (ghost) nem do autor do PR (L5 do protocolo)."""
    return not is_bot and not is_pr_author and login != GHOST_LOGIN
