"""Escolha dos PRs da amostra de deltas (1.4 passo 6)."""

from collections.abc import Sequence

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.sampling.seeded_sampler import SeededSampler

__all__ = ["select_delta_sample"]


def select_delta_sample(
    records: Sequence[PullRequestRecord], size: int, sampler: SeededSampler
) -> frozenset[int]:
    """Devolve os ``pr_id`` de até ``size`` PRs com ``touched_module_count >= 1``.

    Os candidatos são ordenados por ``pr_id`` antes do sorteio, então a ordem de entrada não
    altera o resultado. As linhas devem ser de um único repositório, com ``pr_id`` únicos.

    O chamador deve passar um sorteador derivado por repositório, por exemplo
    ``sampler.derive(f"delta:{repo_id}")``, para que repositórios diferentes não reutilizem
    a mesma sequência de sorteio.
    """
    if size < 0:
        raise ContractViolation(f"delta sample size must be >= 0, got {size}")
    _require_single_repository(records)
    pr_ids = sorted(record.pr_id for record in records if record.touched_module_count >= 1)
    _require_unique(pr_ids)
    return frozenset(sampler.sample(pr_ids, size))


def _require_single_repository(records: Sequence[PullRequestRecord]) -> None:
    repositories = {record.repo_id for record in records}
    if len(repositories) > 1:
        raise ContractViolation("delta sample records span more than one repo_id")


def _require_unique(pr_ids: Sequence[int]) -> None:
    if len(set(pr_ids)) != len(pr_ids):
        raise ContractViolation("duplicate pr_id among delta candidates")
