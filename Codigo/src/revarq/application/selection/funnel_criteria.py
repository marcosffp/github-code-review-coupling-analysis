"""Lista ordenada dos critérios do protocolo (5.1 a 5.4), dos mais baratos aos mais caros."""

from revarq.domain.criteria.criterion import Criterion
from revarq.domain.criteria.funnel_activity import (
    HistoryLengthCriterion,
    RecentCommitCriterion,
    ReviewedVolumeCriterion,
    WindowPullRequestsCriterion,
)
from revarq.domain.criteria.funnel_evidence import FunnelEvidence
from revarq.domain.criteria.funnel_merge import MergeMethodCriterion
from revarq.domain.criteria.funnel_review import (
    BotShareFunnelCriterion,
    CommitsWithoutPullRequestCriterion,
    HumanReviewShareCriterion,
    InlineCommentShareCriterion,
)
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.criteria.funnel_universe import (
    DisjointFromUsedCriterion,
    NotDerivedCriterion,
    NotListOrDocsCriterion,
    OpenLicenseCriterion,
    PrimaryLanguageShareCriterion,
    SelfContainedCriterion,
)
from revarq.domain.criteria.structure_criterion import StructureCriterion
from revarq.domain.criteria.structure_thresholds import StructureThresholds

__all__ = ["funnel_criteria"]


def funnel_criteria(
    thresholds: FunnelThresholds, structure: StructureThresholds | None = None
) -> tuple[Criterion[FunnelEvidence], ...]:
    """U5, U2, U1, U3, U4, U6 (metadados), A1, A2, A3 (uma contagem), depois A4, R1 a R4 e M1.

    Os sete seguintes usam as contagens do funil, que baixam os PRs da janela e são o custo
    alto: só chegam até lá os candidatos que passaram em todos os anteriores. O último é a
    estrutura (5.5 e 5.6), que clona e extrai: só roda para quem passou em todo o resto.
    """
    return (
        DisjointFromUsedCriterion(),
        NotDerivedCriterion(),
        PrimaryLanguageShareCriterion(thresholds),
        NotListOrDocsCriterion(thresholds),
        OpenLicenseCriterion(),
        SelfContainedCriterion(thresholds),
        HistoryLengthCriterion(thresholds),
        RecentCommitCriterion(thresholds),
        WindowPullRequestsCriterion(thresholds),
        ReviewedVolumeCriterion(thresholds),
        HumanReviewShareCriterion(thresholds),
        BotShareFunnelCriterion(thresholds),
        CommitsWithoutPullRequestCriterion(thresholds),
        InlineCommentShareCriterion(thresholds),
        MergeMethodCriterion(thresholds),
        StructureCriterion(structure),
    )
