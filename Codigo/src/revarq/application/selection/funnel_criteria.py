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
    """U5, U2, U1, U3, U4, U6 (metadados), A1, A2, A3 (uma contagem), A4, R1, R2, R4, M1, R3.

    Do mais barato ao mais caro. A4, R1, R2, R4 e M1 usam só os PRs da janela (uma única
    baixa, com a mediana por janela, revisão humana, bots, comentário inline e método de
    merge); R3 exige varrer os commits da janela (dezenas de chamadas) e por isso vem depois
    deles, só para quem passou em todos. O último é a estrutura (5.5 e 5.6), que clona e
    extrai: só roda para quem passou em todo o resto. A ordem muda o primeiro critério
    reprovado registrado, não os limiares nem o veredito.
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
        InlineCommentShareCriterion(thresholds),
        MergeMethodCriterion(thresholds),
        CommitsWithoutPullRequestCriterion(thresholds),
        StructureCriterion(structure),
    )
