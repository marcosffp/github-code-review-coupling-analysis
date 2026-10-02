"""C4: repositório ativo, por commit recente e PRs integrados nos últimos 24 meses.

Convenções: um mês vale 30 dias (``active_months * 30``) e a idade do último commit é
comparada em dias inteiros (piso), para que o ``detail`` nunca contradiga o veredito; um
commit até 24h além do limite ainda conta como dentro da janela. Um ``last_commit_at``
posterior a ``now`` (relógio do autor adiantado) tem a idade limitada a 0 e é sinalizado.
O número de PRs só é consultado se o critério do commit passar, pois pode custar API.
"""

from datetime import UTC

from revarq.domain.criteria._checks import Check, at_least, at_most, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.models.timestamps import require_aware

__all__ = ["ActiveRepositoryCriterion"]

_DAYS_PER_MONTH = 30
_SKEW_NOTE = " (last_commit_at is after now: clock skew, age clamped to 0)"


class ActiveRepositoryCriterion:
    code: str = "C4"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        commit_check = self._commit_check(evidence)
        if not commit_check.passed:
            return combine(self.code, [commit_check])
        prs_check = at_least(
            "merged_prs_last_24_months",
            evidence.merged_prs_last_24_months(),
            self._thresholds.min_merged_prs_24m,
        )
        return combine(self.code, [commit_check, prs_check])

    def _commit_check(self, evidence: RepositoryEvidence) -> Check:
        now = evidence.now()
        require_aware(now, "now")
        age = now.astimezone(UTC) - evidence.metadata().last_commit_at.astimezone(UTC)
        skewed = age.days < 0
        age_days = 0 if skewed else age.days
        check = at_most(
            "days_since_last_commit", age_days, self._thresholds.active_months * _DAYS_PER_MONTH
        )
        return Check(check.passed, check.detail + _SKEW_NOTE) if skewed else check
