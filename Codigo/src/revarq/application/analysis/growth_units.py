"""Unidades módulo x janela do RQ4: SAR encolhido e crescimento relativo de fronteira."""

from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.models.language import Language
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord

__all__ = [
    "GrowthUnit",
    "eligible_units",
    "lagged_units",
    "sixty_day_units",
    "without_largest_growths",
]

type _Key = tuple[str, str, int]


@dataclass(frozen=True, slots=True)
class GrowthUnit:
    """Uma observação do RQ4: o SAR encolhido explica o crescimento relativo da fronteira.

    ``window`` é a janela do crescimento (ou o índice da janela de 60 dias); ``n_prs`` é o
    número de PRs que sustentam o SAR.
    """

    repo_id: str
    module: str
    window: int
    language: Language
    n_prs: int
    sar: float
    growth: float


def eligible_units(units: Sequence[ModuleWindowSarRecord], min_prs: int) -> list[GrowthUnit]:
    """Unidades com ``n_prs >= min_prs``, SAR encolhido e crescimento relativo definidos.

    O crescimento fica indefinido quando não há janela anterior com snapshot ou quando a
    fronteira anterior é 0 (``crescimento_relativo`` vazio); essas unidades saem.
    """
    return sorted(
        (
            GrowthUnit(
                u.repo_id.value, u.module, u.window, u.language, u.prs_count, u.shrunk_sar, growth
            )
            for u in units
            if u.prs_count >= min_prs
            and u.shrunk_sar is not None
            and (growth := u.relative_growth) is not None
        ),
        key=_order,
    )


def lagged_units(units: Sequence[ModuleWindowSarRecord], min_prs: int) -> list[GrowthUnit]:
    """O crescimento da janela ``w`` explicado pelo SAR encolhido da janela ``w - 1`` do módulo.

    O mínimo de PRs vale para a unidade defasada (a que dá o SAR).
    """
    by_key = {_key(u): u for u in units}
    found: list[GrowthUnit] = []
    for unit in units:
        previous = by_key.get((unit.repo_id.value, unit.module, unit.window - 1))
        growth = unit.relative_growth
        if previous is None or growth is None or previous.shrunk_sar is None:
            continue
        if previous.prs_count < min_prs:
            continue
        found.append(
            GrowthUnit(
                unit.repo_id.value,
                unit.module,
                unit.window,
                unit.language,
                previous.prs_count,
                previous.shrunk_sar,
                growth,
            )
        )
    return sorted(found, key=_order)


def sixty_day_units(units: Sequence[ModuleWindowSarRecord], min_prs: int) -> list[GrowthUnit]:
    """Janelas de 60 dias formadas por duas janelas de 30 (``2k - 1`` e ``2k``).

    O crescimento é ``(b[2k] - b[2k-2]) / b[2k-2]`` (indefinido sem as duas janelas ou com
    ``b[2k-2] = 0``). O SAR é a média dos SAR encolhidos das duas janelas ponderada por
    ``n_prs``; o mínimo de PRs vale para a soma.
    """
    by_key = {_key(u): u for u in units}
    found: list[GrowthUnit] = []
    for unit in units:
        if unit.window % 2 != 0:
            continue
        built = _sixty_day(unit, by_key, min_prs)
        if built is not None:
            found.append(built)
    return sorted(found, key=_order)


def _sixty_day(
    last: ModuleWindowSarRecord, by_key: dict[_Key, ModuleWindowSarRecord], min_prs: int
) -> GrowthUnit | None:
    repo, module = last.repo_id.value, last.module
    base = by_key.get((repo, module, last.window - 2))
    if base is None or base.boundary == 0:
        return None
    halves = [last, by_key.get((repo, module, last.window - 1))]
    weighted = [
        (u.prs_count, u.shrunk_sar) for u in halves if u is not None and u.shrunk_sar is not None
    ]
    total = sum(count for count, _ in weighted)
    if total < min_prs or total == 0:
        return None
    sar = sum(count * value for count, value in weighted) / total
    growth = (last.boundary - base.boundary) / base.boundary
    return GrowthUnit(repo, module, last.window // 2, last.language, total, sar, growth)


def without_largest_growths(units: Sequence[GrowthUnit], count: int) -> list[GrowthUnit]:
    """Tira as ``count`` unidades de maior crescimento (empates por repositório e módulo)."""
    ranked = sorted(units, key=lambda u: (-u.growth, _order(u)))
    dropped = {_order(u) for u in ranked[:count]}
    return [u for u in units if _order(u) not in dropped]


def _key(unit: ModuleWindowSarRecord) -> _Key:
    return (unit.repo_id.value, unit.module, unit.window)


def _order(unit: GrowthUnit) -> tuple[str, str, int]:
    return (unit.repo_id, unit.module, unit.window)
