"""Comparação de uma conta com o autor do PR, usada por todas as métricas de revisão."""

from revarq.domain.models.account import Account

__all__ = ["is_pr_author"]


def is_pr_author(author: Account | None, account: Account | None) -> bool:
    """Verdadeiro se ``account`` é o autor; o login é comparado sem diferenciar maiúsculas.

    Conta apagada (``None``) nunca é considerada o autor, porque não há como saber.
    """
    if author is None or account is None:
        return False
    return author.login.lower() == account.login.lower()
