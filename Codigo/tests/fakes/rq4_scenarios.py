"""Dados sintéticos com efeito conhecido para a análise do RQ4."""

from dataclasses import dataclass, replace

import numpy

from revarq.domain.models.language import Language
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from tests.fakes.rq3_scenarios import Rq3Scenario, rq3_input
from tests.fakes.sar_builders import module_window_sar_row

__all__ = ["Rq4Scenario", "rq4_input"]


@dataclass(frozen=True, slots=True)
class Rq4Scenario:
    """``effect`` é o coeficiente verdadeiro do SAR encolhido no crescimento relativo.

    Com ``lagged`` o crescimento de uma janela depende do SAR da janela anterior do módulo.
    """

    effect: float
    repos: int = 24
    modules: int = 4
    windows: int = 10
    seed: int = 21
    outliers: int = 0
    with_prs: bool = False
    lagged: bool = False


def _language(index: int) -> Language:
    return Language.PYTHON if index % 2 == 0 else Language.TYPESCRIPT


def rq4_input(scenario: Rq4Scenario) -> StudyAnalysisInput:
    """Unidades com intercepto de repositório e de módulo; PRs só se ``with_prs``."""
    rng = numpy.random.default_rng(scenario.seed)
    units: list[ModuleWindowSarRecord] = []
    for index in range(scenario.repos):
        repo = f"o/r{index:02d}"
        repo_shift = rng.normal(scale=0.15)
        for module in range(scenario.modules):
            module_shift = rng.normal(scale=0.1)
            previous = float(rng.uniform(0.1, 0.9))
            for window in range(1, scenario.windows + 1):
                sar = float(rng.uniform(0.1, 0.9))
                driver = previous if scenario.lagged else sar
                growth = scenario.effect * driver + repo_shift + module_shift
                growth += rng.normal(scale=0.1)
                previous = sar
                units.append(
                    module_window_sar_row(
                        f"m{module}",
                        window,
                        repo,
                        language=_language(index),
                        prs_count=int(rng.integers(1, 9)),
                        mean_sar=sar,
                        shrunk_sar=sar,
                        boundary=int(rng.integers(5, 20)),
                        relative_growth=float(growth),
                    )
                )
    units = _with_outliers(units, scenario.outliers)
    census = rq3_input(Rq3Scenario(effect=0.0, repos=scenario.repos)) if scenario.with_prs else None
    return StudyAnalysisInput(
        census.pull_requests if census else (),
        census.pr_edges if census else (),
        tuple(units),
    )


def _with_outliers(units: list[ModuleWindowSarRecord], count: int) -> list[ModuleWindowSarRecord]:
    """Troca o crescimento das ``count`` unidades de mais PRs por um valor absurdo."""
    ranked = sorted(range(len(units)), key=lambda i: (-units[i].prs_count, i))[:count]
    chosen = set(ranked)
    return [
        replace(unit, relative_growth=500.0) if index in chosen else unit
        for index, unit in enumerate(units)
    ]
