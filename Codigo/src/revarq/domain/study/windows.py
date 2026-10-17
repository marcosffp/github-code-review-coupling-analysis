"""Exposição (``x_k``), crescimento (``g_{k+1}``) e pares válidos da RQ4 (v1.3, 6.3 e 6.4)."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from statistics import fmean

from revarq.domain.errors import ContractViolation
from revarq.domain.study.calendar import StudyCalendar
from revarq.domain.study.structure import relative_growth

__all__ = [
    "WindowExposure",
    "growth_by_window",
    "reviewed_by_window",
    "snapshot_usable",
    "valid_pair_windows",
    "valid_pairs_from",
    "window_exposures",
]


@dataclass(frozen=True, slots=True)
class WindowExposure:
    """Um repositório numa janela: PRs mesclados, os revisados e ``x_k``.

    ``x`` é a média do SAR residual dos PRs da janela e só existe com pelo menos ``n_min`` PRs
    revisados; do contrário é ``None`` (``NA``), nunca 0.
    """

    window: int
    prs: int
    reviewed_prs: int
    x: float | None


def window_exposures(
    observations: Iterable[tuple[int, float | None, bool]], n_min: int, calendar: StudyCalendar
) -> tuple[WindowExposure, ...]:
    """Uma linha por janela de 1 a ``calendar.count``, mesmo as vazias.

    Cada observação é ``(janela, sar_residual, revisado)`` de um PR da população principal. Um
    resíduo ``None`` (repositório de um só PR) conta como PR mas não entra na média.
    """
    if n_min < 1:
        raise ContractViolation(f"n_min must be >= 1, got {n_min}")
    residuals: dict[int, list[float]] = defaultdict(list)
    counts: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    for window, residual, reviewed in observations:
        if not 1 <= window <= calendar.count:
            raise ContractViolation(f"unknown window: {window}")
        counts[window][0] += 1
        counts[window][1] += int(reviewed)
        if residual is not None:
            residuals[window].append(residual)
    rows: list[WindowExposure] = []
    for window in calendar.windows():
        prs, reviewed_prs = counts.get(window, [0, 0])
        usable = reviewed_prs >= n_min and bool(residuals[window])
        rows.append(
            WindowExposure(window, prs, reviewed_prs, fmean(residuals[window]) if usable else None)
        )
    return tuple(rows)


def snapshot_usable(production_files: int, parsed_files: int, min_parsed_ratio: float) -> bool:
    """Cobertura de parse do snapshot (S2 por snapshot): abaixo do mínimo a métrica é ``NA``."""
    if production_files < 0 or not 0 <= parsed_files <= production_files:
        raise ContractViolation("parsed files must be within [0, production files]")
    return production_files > 0 and parsed_files / production_files >= min_parsed_ratio


def growth_by_window(
    edges: Mapping[int, int | None], calendar: StudyCalendar
) -> dict[int, float | None]:
    """``g_{k+1} = (E_{k+1} - E_k) / E_k`` para ``k`` de 1 a ``count - 1``.

    ``edges`` mapeia o índice do snapshot (``S_k``, de 1 a ``count``) a ``E_k``, ou a ``None`` se
    o snapshot falta ou a cobertura de parse é menor que 90%. ``None`` em um dos extremos ou
    ``E_k = 0`` dá ``None``.
    """
    growth: dict[int, float | None] = {}
    for window in range(1, calendar.count):
        before, after = edges.get(window), edges.get(window + 1)
        growth[window] = None if before is None or after is None else relative_growth(before, after)
    return growth


def valid_pair_windows(
    exposures: Iterable[WindowExposure], growth: Mapping[int, float | None], calendar: StudyCalendar
) -> tuple[int, ...]:
    """Os ``k`` com par ``(x_k, g_{k+1})`` válido; não precisam ser consecutivos (6.4)."""
    exposure_valid = [row.window for row in exposures if row.x is not None]
    growth_defined = [window for window, value in growth.items() if value is not None]
    return calendar.rq4_pairs(exposure_valid, growth_defined)


def reviewed_by_window(
    reviewed_flags: Iterable[tuple[datetime, bool]], calendar: StudyCalendar
) -> tuple[int, ...]:
    """PRs revisados em cada janela de 1 a ``count``: o insumo de ``x_k`` válido (A2).

    Cada item é ``(mergedAt, revisado)`` de um PR de autor humano. PR no resto do período ou fora
    dele não conta.
    """
    counts = [0] * calendar.count
    for merged_at, reviewed in reviewed_flags:
        window = calendar.window_of(merged_at)
        if window is not None and reviewed:
            counts[window - 1] += 1
    return tuple(counts)


def valid_pairs_from(
    reviewed: Sequence[int],
    edges_by_snapshot: Sequence[int | None],
    n_min: int,
    calendar: StudyCalendar,
) -> tuple[int, ...]:
    """Os ``k`` com par válido, calculados dos insumos gravados como evidência.

    ``reviewed[k - 1]`` são os PRs revisados da janela ``k``; ``edges_by_snapshot[k]`` é ``E_k`` do
    snapshot ``S_k`` (``k`` de 0 a ``count``), ou ``None`` se ele falta ou a cobertura de parse é
    menor que 90%. Com os dois guardados, ``n_min`` e ``k_min`` das sensibilidades (7.3) saem da
    evidência bruta, sem nova extração.
    """
    if len(reviewed) != calendar.count or len(edges_by_snapshot) != calendar.count + 1:
        raise ContractViolation("pair inputs must have one entry per window and per snapshot")
    exposure_valid = [window for window in calendar.windows() if reviewed[window - 1] >= n_min]
    edges = {k: edges_by_snapshot[k] for k in range(1, calendar.count + 1)}
    growth = growth_by_window(edges, calendar)
    growth_defined = [window for window, value in growth.items() if value is not None]
    return calendar.rq4_pairs(exposure_valid, growth_defined)
