"""Censo de PRs de um repositório: todos os integrados no branch padrão dentro das janelas."""

from collections.abc import Sequence
from datetime import datetime
from typing import NamedTuple

from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.window_assigner import WindowAssigner

__all__ = ["PlacedPullRequest", "census_of_pull_requests", "collection_intervals"]

type Interval = tuple[datetime, datetime]


class PlacedPullRequest(NamedTuple):
    """Um PR do censo com a janela por release e a janela fixa; ao menos uma existe."""

    pr: PullRequest
    window: WindowIndex | None
    fixed_window: int | None


def collection_intervals(releases: Interval, grid: FixedWindowGrid | None) -> tuple[Interval, ...]:
    """Os intervalos ``(início, fim]`` a buscar: a união do intervalo das releases e da grade.

    Sem grade, só o das releases (o comportamento do piloto). Com grade, os dois se fundem em um
    se tiverem ponto em comum ou se encostarem, e ficam separados se houver uma lacuna, para
    não buscar os PRs de um intervalo morto entre eles.
    """
    if grid is None:
        return (releases,)
    first, second = sorted((releases, grid.span()))
    if second[0] <= first[1]:
        return ((first[0], max(first[1], second[1])),)
    return (first, second)


def census_of_pull_requests(
    prs: Sequence[PullRequest],
    assigner: WindowAssigner,
    default_branch: str,
    grid: FixedWindowGrid | None = None,
) -> tuple[PlacedPullRequest, ...]:
    """Todos os PRs integrados em ``default_branch`` com ``merged_at`` dentro das janelas.

    Uma janela é a por release (``assigner``) ou a fixa de 30 dias (``grid``); o PR fica se tiver
    ao menos uma das duas. Não há amostra nem filtro de autor ou de revisão (L1, L6, D2 do
    protocolo): PRs de bots, de agentes de IA e sem revisão ficam, e são marcados depois. Só saem
    os PRs que não pertencem ao censo: não integrados, de outra base, sem os SHAs de merge e de
    pai (não há como extrair o código deles) e fora das duas janelas. O resultado vem ordenado
    pelo número do PR e sem repetição.
    """
    merged = MergedIntoBranch(default_branch)
    placed: dict[int, PlacedPullRequest] = {}
    for pr in sorted(prs, key=lambda item: item.number):
        if pr.merged_at is None or not merged.accepts(pr):
            continue
        window = assigner.window_of(pr.merged_at)
        fixed = None if grid is None else grid.window_of(pr.merged_at)
        if window is not None or fixed is not None:
            placed[pr.number] = PlacedPullRequest(pr, window, fixed)
    return tuple(placed.values())
