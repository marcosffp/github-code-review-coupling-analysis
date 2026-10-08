"""Escolha dos PRs do gate da extração local ao diff (protocolo 7.9, semente 42)."""

from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.size_band import SizeBand
from revarq.domain.sampling.seeded_sampler import SeededSampler

__all__ = ["GateCandidate", "select_gate_sample"]


@dataclass(frozen=True, slots=True)
class GateCandidate:
    """Um PR elegível ao gate: tem ``pr_arestas`` ``ok``, janela fixa e uma faixa de tamanho."""

    repo: RepoId
    pr_id: int
    window: int
    band: SizeBand


def select_gate_sample(
    candidates: Sequence[GateCandidate], size: int, sampler: SeededSampler
) -> list[GateCandidate]:
    """Até ``size`` candidatos, estratificados por (janela fixa, faixa de tamanho).

    Cada estrato é embaralhado com um sorteador derivado do seu nome, e a escolha percorre os
    estratos em ordem (janela, faixa) tirando um candidato de cada por rodada até completar
    ``size``: todo estrato aparece antes de qualquer um repetir, e um estrato pequeno é levado
    inteiro enquanto os grandes dividem o resto. A ordem de entrada não altera o resultado e a
    saída vem ordenada por (repositório, número).

    O chamador deve passar um sorteador derivado por linguagem, para que as linguagens não
    reutilizem a mesma sequência de sorteio.
    """
    if size < 0:
        raise ContractViolation(f"gate sample size must be >= 0, got {size}")
    queues = _shuffled_strata(candidates, sampler)
    chosen: list[GateCandidate] = []
    while len(chosen) < size and any(queues.values()):
        for key in sorted(queues):
            if len(chosen) < size and queues[key]:
                chosen.append(queues[key].pop(0))
    return sorted(chosen, key=lambda item: (item.repo.value, item.pr_id))


def _shuffled_strata(
    candidates: Sequence[GateCandidate], sampler: SeededSampler
) -> dict[tuple[int, str], list[GateCandidate]]:
    strata: dict[tuple[int, str], list[GateCandidate]] = {}
    for candidate in sorted(candidates, key=lambda item: (item.repo.value, item.pr_id)):
        strata.setdefault((candidate.window, candidate.band.value), []).append(candidate)
    return {
        key: sampler.derive(f"stratum:{key[0]}:{key[1]}").sample(items, len(items))
        for key, items in strata.items()
    }
