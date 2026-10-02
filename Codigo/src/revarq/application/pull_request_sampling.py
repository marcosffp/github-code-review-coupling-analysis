"""Amostra de PRs elegíveis de um repositório (1.4, passos 1 a 4)."""

from collections.abc import Sequence

from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.window_assigner import WindowAssigner
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.domain.sampling.window_quota_sampler import WindowQuotaSampler

__all__ = ["sample_pull_requests"]

type _Placed = tuple[PullRequest, WindowIndex]


def sample_pull_requests(  # noqa: PLR0913, PLR0917 - assinatura definida pelo plano
    prs: Sequence[PullRequest],
    assigner: WindowAssigner,
    eligibility: PullRequestEligibility,
    sampler: SeededSampler,
    repo: RepoId,
    total: int,
) -> tuple[_Placed, ...]:
    """Sorteia até ``total`` PRs elegíveis, com cota igual por janela.

    Os PRs fora das janelas e os inelegíveis saem. Uma janela sem elegíveis conserva a
    sua cota e o resto vem das outras. Dentro de cada janela os PRs vão ordenados por
    número, então a ordem de entrada não altera o sorteio. O resultado sai ordenado por
    número do PR.
    """
    by_window = _group_by_window(_eligible_in_windows(prs, assigner, eligibility), assigner)
    quota_sampler = WindowQuotaSampler(sampler.derive(f"prs:{repo}"))
    chosen = quota_sampler.sample(by_window, total)
    return tuple(sorted(chosen, key=lambda placed: placed[0].number))


def _eligible_in_windows(
    prs: Sequence[PullRequest], assigner: WindowAssigner, eligibility: PullRequestEligibility
) -> list[_Placed]:
    placed: list[_Placed] = []
    for pr in prs:
        window = None if pr.merged_at is None else assigner.window_of(pr.merged_at)
        if window is not None and eligibility.is_eligible(pr):
            placed.append((pr, window))
    return placed


def _group_by_window(
    placed: Sequence[_Placed], assigner: WindowAssigner
) -> dict[WindowIndex, list[_Placed]]:
    """Todas as janelas entram, mesmo vazias, para a cota ser ``total // nº de janelas``."""
    grouped: dict[WindowIndex, list[_Placed]] = {window: [] for window in assigner.windows}
    for item in sorted(placed, key=lambda entry: entry[0].number):
        grouped[item[1]].append(item)
    return grouped
