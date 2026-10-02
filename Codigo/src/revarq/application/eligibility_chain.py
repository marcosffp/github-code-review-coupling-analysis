"""Composição das regras de elegibilidade de PR da seção 1.4, na ordem do plano."""

from revarq.domain.eligibility.author_is_human import AuthorIsHuman
from revarq.domain.eligibility.has_human_reviewer import HasHumanReviewer
from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.eligibility.touches_production_code import TouchesProductionCode
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["eligibility_chain"]


def eligibility_chain(
    base_branch: str, bots: BotDetector, classifier: ProductionFileClassifier
) -> PullRequestEligibility:
    """Integrado na branch principal, autor humano, revisor humano e código de produção."""
    return PullRequestEligibility(
        [
            MergedIntoBranch(base_branch),
            AuthorIsHuman(bots),
            HasHumanReviewer(bots),
            TouchesProductionCode(classifier),
        ]
    )
