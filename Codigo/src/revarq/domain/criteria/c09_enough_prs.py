"""C9: PRs elegíveis suficientes no total e em cada janela.

Esperam-se as janelas W1..W{window_count}. Uma janela ausente do mapeamento conta como 0 e
reprova o repositório, com o ``detail`` nomeando a janela; uma chave fora desse intervalo é
dado inconsistente e levanta ``ContractViolation``.
"""

from collections.abc import Mapping

from revarq.domain.criteria._checks import Check, at_least, combine
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.errors import ContractViolation
from revarq.domain.models.window_index import WindowIndex

__all__ = ["EnoughPullRequestsCriterion"]


class EnoughPullRequestsCriterion:
    code: str = "C9"

    def __init__(self, thresholds: AcceptanceThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        expected = [WindowIndex(number) for number in range(1, self._thresholds.window_count + 1)]
        reported = evidence.eligible_prs_per_window()
        _require_known_windows(reported, expected)
        counts = {window: reported.get(window, 0) for window in expected}
        smallest = min(counts, key=lambda window: (counts[window], window))
        checks = [
            at_least("total_eligible_prs", sum(counts.values()), self._thresholds.min_eligible_prs),
            at_least(f"prs_in_{smallest}", counts[smallest], self._thresholds.min_prs_per_window),
        ]
        missing = [window for window in expected if window not in reported]
        if missing:
            labels = ", ".join(window.label for window in missing)
            checks.append(Check(False, f"missing windows counted as 0: {labels}"))
        return combine(self.code, checks)


def _require_known_windows(
    reported: Mapping[WindowIndex, int], expected: list[WindowIndex]
) -> None:
    unknown = sorted(set(reported) - set(expected))
    if unknown:
        labels = ", ".join(window.label for window in unknown)
        raise ContractViolation(f"unexpected windows in eligible PR counts: {labels}")
