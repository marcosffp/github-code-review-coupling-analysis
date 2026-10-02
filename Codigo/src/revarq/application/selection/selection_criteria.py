"""Lista ordenada dos critérios da etapa 1 (C1 a C10)."""

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c01_language import LanguageCriterion
from revarq.domain.criteria.c02_software_project import SoftwareProjectCriterion
from revarq.domain.criteria.c03_large import LargeRepositoryCriterion
from revarq.domain.criteria.c04_active import ActiveRepositoryCriterion
from revarq.domain.criteria.c05_releases import StableReleasesCriterion
from revarq.domain.criteria.c06_reviewers import DistinctReviewersCriterion
from revarq.domain.criteria.c07_real_review import RealReviewCriterion
from revarq.domain.criteria.c08_bots import BotShareCriterion
from revarq.domain.criteria.c09_enough_prs import EnoughPullRequestsCriterion
from revarq.domain.criteria.c10_merged_at import MergedAtCoverageCriterion
from revarq.domain.criteria.criterion import RepositoryCriterion
from revarq.domain.models.language import Language

__all__ = ["selection_criteria"]


def selection_criteria(
    thresholds: AcceptanceThresholds, language_of_search: Language
) -> tuple[RepositoryCriterion, ...]:
    """C1 (com a linguagem da busca) a C10, na ordem em que a avaliação os executa.

    C11 e C12 ficam de fora: dependem do código-fonte e rodam depois, na etapa 3.
    """
    return (
        LanguageCriterion(language_of_search),
        SoftwareProjectCriterion(),
        LargeRepositoryCriterion(thresholds),
        ActiveRepositoryCriterion(thresholds),
        StableReleasesCriterion(thresholds),
        DistinctReviewersCriterion(thresholds),
        RealReviewCriterion(thresholds),
        BotShareCriterion(thresholds),
        EnoughPullRequestsCriterion(thresholds),
        MergedAtCoverageCriterion(thresholds),
    )
