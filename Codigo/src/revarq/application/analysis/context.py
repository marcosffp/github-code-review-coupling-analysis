"""O que as análises principais (RQ3 e RQ4) recebem além dos dados."""

from dataclasses import dataclass

from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.ports.study_statistics import StudyStatistics

__all__ = ["AnalysisContext"]


@dataclass(frozen=True, slots=True)
class AnalysisContext:
    """Estatística, cortes de ``[analysis]`` e a semente (``run.seed``) do bootstrap."""

    stats: StudyStatistics
    settings: AnalysisSettings
    seed: int
