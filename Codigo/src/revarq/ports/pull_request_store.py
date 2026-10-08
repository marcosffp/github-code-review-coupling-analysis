"""Porta de gravação de PRs coletados: um PR e suas linhas filhas, juntos."""

from collections.abc import Sequence
from typing import Protocol

from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["PullRequestStore"]


class PullRequestStore(Protocol):
    """Onde os PRs coletados ficam, com as reviews, os comentários, os arquivos e os commits.

    Garantia central: **uma linha em ``pr_dados`` significa que todas as linhas filhas do PR
    estão gravadas**. ``records_of`` lista só os PRs que têm essa linha, então quem retoma uma
    coleta refaz todo PR que não aparece ali.

    Como cada adaptador cumpre a garantia:

    - SQLite: ``save`` é uma única transação em todas as tabelas; uma queda ou um erro no meio
      não deixa nada do PR (nem filho sem pai).
    - CSV: ``save`` grava um arquivo por vez, os filhos primeiro e a linha do PR por último
      (cada arquivo é trocado atomicamente, mas não há transação entre arquivos). Uma queda no
      meio deixa filhos sem a linha do PR; o PR conta como não coletado e é gravado de novo por
      inteiro (as linhas filhas do PR são sempre trocadas, nunca acumuladas).
    """

    def records_of(self, repo: RepoId) -> list[PullRequestRecord]:
        """As linhas de ``pr_dados`` do repositório, isto é, os PRs completos."""
        ...

    def save(self, bundle: PullRequestBundle) -> None:
        """Grava o PR e todas as suas linhas filhas, trocando as que o PR já tinha."""
        ...

    def update_records(self, repo: RepoId, records: Sequence[PullRequestRecord]) -> None:
        """Troca as linhas de ``pr_dados`` do repositório por ``records`` (só essa tabela).

        Serve para corrigir campos derivados do conjunto todo (a amostra de ΔI); as linhas
        filhas não mudam, então a garantia central se mantém.
        """
        ...

    def remove_repository(self, repo: RepoId) -> None:
        """Apaga todos os PRs do repositório, de ``pr_dados`` e das tabelas filhas.

        A linha do PR sai primeiro, para nunca sobrar uma linha de PR sem filhos.
        """
        ...
