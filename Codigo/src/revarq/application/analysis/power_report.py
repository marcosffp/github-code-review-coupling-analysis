"""Poder, confiabilidade do SAR e leitura do efeito nas escalas observada e do construto."""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY, CLASS_PRINCIPAL
from revarq.application.analysis.units import Unit
from revarq.domain.inference.resampling import Reliability
from revarq.domain.models.language import Language
from revarq.ports.analysis_sink import Cell

__all__ = [
    "POWER_HEADER",
    "RELIABILITY_HEADER",
    "Effect",
    "PowerCase",
    "RqReport",
    "power_row",
    "reliability_report",
    "standardized_effect",
]

POWER_HEADER = (
    "rq",
    "teste",
    "status_modelo",
    "n",
    "n_repos",
    "n_efetivo_kish",
    "n_efetivo_conservador",
    "rho_min_80_kish",
    "rho_min_90_kish",
    "rho_min_80_conservador",
    "rho_min_90_conservador",
    "rho_min_alvo",
    "g10",
    "efeito_observado",
    "efeito_ic_baixo",
    "efeito_ic_alto",
    "confiabilidade",
    "efeito_construto",
    "construto_ic_baixo",
    "construto_ic_alto",
    "ic_exclui_030_observado",
    "ic_exclui_030_construto",
    "classe",
)
RELIABILITY_HEADER = (
    "escopo",
    "n_unidades",
    "n_repos",
    "status",
    "split_half_r",
    "spearman_brown",
    "corte",
    "g8",
    "classe",
)

_MODERATE_RHO: Final = 0.30
_POWERS: Final = (0.8, 0.9)
_YES: Final = "sim"
_NO: Final = "nao"
_G_OK: Final = "ok"
_G_BELOW: Final = "abaixo do corte"
_G_ABOVE: Final = "acima do corte"
_G_UNDEFINED: Final = "indeterminado"


@dataclass(frozen=True, slots=True)
class Effect:
    """Efeito padronizado (``coeficiente * dp(x) / dp(y)``) com o IC de 95%: a escala de rho."""

    rho: float
    ci_low: float
    ci_high: float


@dataclass(frozen=True, slots=True)
class PowerCase:
    """Um teste principal visto pelo poder: tamanho dos repositórios, efeito e confiabilidade."""

    rq: str
    test: str
    status: str
    cluster_sizes: tuple[int, ...]
    effect: Effect | None
    reliability: Reliability


@dataclass(frozen=True, slots=True)
class RqReport:
    """O que cada análise principal entrega à etapa para ``poder`` e ``confiabilidade_sar``."""

    power_rows: tuple[list[Cell], ...]
    reliability_rows: tuple[list[Cell], ...]


def standardized_effect(
    coefficient: float,
    interval: tuple[float, float],
    x: Sequence[float],
    y: Sequence[float],
) -> Effect | None:
    """O coeficiente (e o IC) na escala de rho; ``None`` se ``x`` ou ``y`` não varia."""
    if len(x) < 2 or len(y) < 2:  # noqa: PLR2004 - o desvio amostral pede dois pontos
        return None
    sd_x, sd_y = statistics.stdev(x), statistics.stdev(y)
    if sd_x == 0 or sd_y == 0:
        return None
    scale = sd_x / sd_y
    return Effect(coefficient * scale, interval[0] * scale, interval[1] * scale)


def reliability_report(
    context: AnalysisContext, units: Sequence[Unit]
) -> tuple[Reliability, list[list[Cell]]]:
    """Split-half do SAR por unidade, dentro do repositório: o geral e um por linguagem.

    Devolve a confiabilidade geral (a usada na atenuação) e as linhas de
    ``confiabilidade_sar``. O gate G8 compara o ``split_half_r`` (sem a correção de
    Spearman-Brown, o mais conservador) com ``reliability_min``.
    """
    languages = sorted({unit.language for unit in units}, key=lambda language: language.value)
    scopes: list[tuple[str, Language | None]] = [("geral", None)]
    scopes += [(language.value, language) for language in languages]
    results = [(label, _split_half(context, units, language)) for label, language in scopes]
    rows = [_reliability_row(context, label, result) for label, result in results]
    return results[0][1], rows


def _split_half(
    context: AnalysisContext, units: Sequence[Unit], language: Language | None
) -> Reliability:
    chosen = [unit for unit in units if language is None or unit.language is language]
    return context.stats.split_half_reliability(
        [unit.sars for unit in chosen], [unit.repo_id for unit in chosen], seed=context.seed
    )


def _reliability_row(context: AnalysisContext, label: str, result: Reliability) -> list[Cell]:
    cutoff = context.settings.reliability_min
    if result.split_half_r is None:
        gate = _G_UNDEFINED
    else:
        gate = _G_OK if result.split_half_r >= cutoff else _G_BELOW
    return [
        label,
        result.n_units,
        result.n_groups,
        result.status,
        result.split_half_r,
        result.spearman_brown,
        cutoff,
        gate,
        CLASS_PRINCIPAL if label == "geral" else CLASS_EXPLORATORY,
    ]


def power_row(context: AnalysisContext, case: PowerCase) -> list[Cell]:
    """A linha de ``poder`` de um teste principal.

    O n efetivo vem dos tamanhos dos repositórios (Kish) ou do número de repositórios
    (conservador); o rho mínimo detectável usa 80% e 90% de poder. O efeito é corrigido pela
    atenuação com a confiabilidade de Spearman-Brown do SAR, e o IC é conferido contra
    ``|rho| >= 0,30`` nas duas escalas.
    """
    stats = context.stats
    sizes = list(case.cluster_sizes)
    kish, conservative = stats.kish_effective_n(sizes), stats.conservative_effective_n(sizes)
    kish_mde = [stats.minimum_detectable_rho(kish, power) for power in _POWERS]
    safe_mde = [stats.minimum_detectable_rho(float(conservative), power) for power in _POWERS]
    construct = _construct(context, case)
    return [
        case.rq,
        case.test,
        case.status,
        sum(sizes),
        len(sizes),
        kish,
        conservative,
        *kish_mde,
        *safe_mde,
        context.settings.mde_target,
        _target_gate(safe_mde[0], context.settings.mde_target),
        *_observed(case.effect),
        case.reliability.spearman_brown,
        *construct[:3],
        _excludes(context, case.effect),
        _excludes(context, _construct_effect(construct)),
        CLASS_PRINCIPAL,
    ]


def _target_gate(mde: float | None, target: float) -> str:
    if mde is None:
        return _G_UNDEFINED
    return _G_OK if mde <= target else _G_ABOVE


def _observed(effect: Effect | None) -> list[Cell]:
    if effect is None:
        return [None, None, None]
    return [effect.rho, effect.ci_low, effect.ci_high]


def _construct(context: AnalysisContext, case: PowerCase) -> tuple[float | None, ...]:
    reliability = case.reliability.spearman_brown
    if case.effect is None or reliability is None:
        return (None, None, None)
    effect = case.effect
    stats = context.stats
    return (
        stats.attenuation_corrected(effect.rho, reliability),
        stats.attenuation_corrected(effect.ci_low, reliability),
        stats.attenuation_corrected(effect.ci_high, reliability),
    )


def _construct_effect(construct: tuple[float | None, ...]) -> Effect | None:
    rho, low, high = construct
    if rho is None or low is None or high is None:
        return None
    return Effect(rho, low, high)


def _excludes(context: AnalysisContext, effect: Effect | None) -> str | None:
    if effect is None:
        return None
    excluded = context.stats.ci_excludes(effect.ci_low, effect.ci_high, _MODERATE_RHO)
    return _YES if excluded else _NO
