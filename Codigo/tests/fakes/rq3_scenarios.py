"""Dados sintéticos com efeito conhecido para a análise do RQ3."""

import math
from dataclasses import dataclass

import numpy

from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from tests.fakes.pr_edge_builders import pr_edge_row
from tests.fakes.sar_builders import sar_row

__all__ = ["Rq3Scenario", "rq3_input"]


@dataclass(frozen=True, slots=True)
class Rq3Scenario:
    """``effect`` é o coeficiente verdadeiro do SAR residual em ``log1p(churn_total)``."""

    effect: float
    repos: int = 30
    prs_per_repo: int = 30
    seed: int = 11
    repo_exposure_sd: float = 0.3
    repo_error_sd: float = 0.8


def _language(repo_index: int) -> Language:
    return Language.PYTHON if repo_index % 2 == 0 else Language.TYPESCRIPT


def rq3_input(scenario: Rq3Scenario) -> StudyAnalysisInput:
    """PRs com explicativa e erro correlacionados dentro do repositório (efeito de grupo)."""
    rng = numpy.random.default_rng(scenario.seed)
    prs: list[PullRequestSarRecord] = []
    edges = []
    unit_signal: dict[tuple[str, int], float] = {}
    for repo_index in range(scenario.repos):
        repo = f"o/r{repo_index:02d}"
        exposure_shift = rng.normal(scale=scenario.repo_exposure_sd)
        error_shift = rng.normal(scale=scenario.repo_error_sd)
        for number in range(1, scenario.prs_per_repo + 1):
            residual = exposure_shift + rng.normal()
            lines = int(rng.integers(5, 800))
            files = int(rng.integers(1, 30))
            noise = rng.normal(scale=0.3)
            signal = unit_signal.setdefault((repo, number % 6), float(rng.normal()))
            score = float(min(1.0, max(0.0, 0.5 + 0.2 * signal + 0.05 * rng.normal())))
            log_churn = (
                3.0 + scenario.effect * residual + 0.3 * math.log1p(lines) + error_shift + noise
            )
            churn = max(round(math.expm1(max(log_churn, 0.0))), 0)
            between = churn // 2
            prs.append(
                sar_row(
                    number,
                    repo,
                    language=_language(repo_index),
                    sar_residual=float(residual),
                    review_activity_score=score,
                    sar_minmax=float(rng.uniform()),
                    sar_winsor=float(rng.uniform()),
                    changed_lines=lines,
                    changed_files=files,
                    fixed_window=1 + number % 6,
                    touched_module_count=1,
                    had_human_review=bool(number % 5),
                    large=lines > 700,
                )
            )
            edges.append(
                pr_edge_row(
                    number,
                    repo,
                    churn_total=churn,
                    churn_between=between,
                    churn_within=churn - between,
                    boundary_delta=between // 2,
                    touched_modules=(f"m{number % 3}",),
                )
            )
    return StudyAnalysisInput(tuple(prs), tuple(edges), ())
