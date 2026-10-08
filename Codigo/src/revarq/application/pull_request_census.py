"""Censo de PRs de um repositório: todos os integrados no branch padrão dentro das janelas."""

from collections.abc import Sequence

from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.window_assigner import WindowAssigner

__all__ = ["census_of_pull_requests"]

type _Placed = tuple[PullRequest, WindowIndex]


def census_of_pull_requests(
    prs: Sequence[PullRequest], assigner: WindowAssigner, default_branch: str
) -> tuple[_Placed, ...]:
    """Todos os PRs integrados em ``default_branch`` com ``merged_at`` dentro das janelas.

    Não há amostra nem filtro de autor ou de revisão (L1, L6, D2 do protocolo): PRs de bots, de
    agentes de IA e sem revisão ficam, e são marcados depois. Só saem os PRs que não pertencem
    ao censo: não integrados, de outra base, sem os SHAs de merge e de pai (não há como
    extrair o código deles) e fora das janelas. O resultado vem ordenado pelo número do PR.
    """
    merged = MergedIntoBranch(default_branch)
    placed: list[_Placed] = []
    for pr in sorted(prs, key=lambda item: item.number):
        window = None if pr.merged_at is None else assigner.window_of(pr.merged_at)
        if window is not None and merged.accepts(pr):
            placed.append((pr, window))
    return tuple(placed)
