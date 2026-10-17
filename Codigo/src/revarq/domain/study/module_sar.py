"""SAR do módulo na janela e o SAR encolhido (v1.3, 6.3).

O SAR do módulo na janela ``k`` é a média do SAR dos PRs mesclados em ``k`` que tocam o módulo; vale
com ao menos 3 PRs, senão é ``NA``. O encolhimento é empirical Bayes com ``μ`` e ``τ²`` **centrados
por repositório**: cada observação perde a média do próprio repositório, a variância entre
unidades (``τ²``) e dentro delas (``σ²``) é estimada sobre os resíduos de todos os repositórios, e a
média do repositório volta no fim. Assim a unidade é puxada para a média do seu repositório, não
para a média geral, e a diferença entre repositórios não infla ``τ²``.
"""

import math
from collections import defaultdict
from collections.abc import Hashable, Iterable
from dataclasses import dataclass

from revarq.domain.metrics.empirical_bayes import shrink

__all__ = ["MIN_PRS_PER_UNIT", "UnitSar", "module_unit_sars"]

MIN_PRS_PER_UNIT = 3


@dataclass(frozen=True, slots=True)
class UnitSar:
    """Uma unidade (repositório, módulo, período) com ao menos o mínimo de PRs."""

    prs: int
    mean: float
    shrunk: float | None


def module_unit_sars[R: Hashable, U: Hashable](
    observations: Iterable[tuple[R, U, float]], minimum: int = MIN_PRS_PER_UNIT
) -> dict[tuple[R, U], UnitSar]:
    """``observations`` são ``(repositório, unidade, valor)``, uma por PR e módulo tocado.

    Só as unidades com ``minimum`` ou mais observações entram no resultado; as outras são ``NA``.
    """
    rows = list(observations)
    by_repo: dict[R, list[float]] = defaultdict(list)
    by_unit: dict[tuple[R, U], list[float]] = defaultdict(list)
    for repo, unit, value in rows:
        by_repo[repo].append(value)
        by_unit[(repo, unit)].append(value)
    repo_mean = {repo: math.fsum(values) / len(values) for repo, values in by_repo.items()}
    keys = sorted((key for key, values in by_unit.items() if len(values) >= minimum), key=repr)
    centered = [[v - repo_mean[key[0]] for v in by_unit[key]] for key in keys]
    estimates = shrink(centered).estimates
    return {
        key: UnitSar(
            len(by_unit[key]),
            math.fsum(by_unit[key]) / len(by_unit[key]),
            None if estimate is None else repo_mean[key[0]] + estimate,
        )
        for key, estimate in zip(keys, estimates, strict=True)
    }
