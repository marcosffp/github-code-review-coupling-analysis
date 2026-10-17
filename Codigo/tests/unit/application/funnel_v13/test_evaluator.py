from datetime import UTC, datetime

import pytest

from revarq.application.funnel_v13.evaluator import evaluate_candidate
from revarq.application.funnel_v13.evidence import PullRequestHarvest, StructuralMeasures
from revarq.domain.errors import RepositoryUnavailable, TransientError
from revarq.domain.funnel.states import CriterionState, Decision, Rq
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata

T = FunnelV13Thresholds()
_OK_HARVEST = PullRequestHarvest(100, 100, 90)
_GOOD = StructuralMeasures(10, 10, 40, 100, 98, 200, 20, 6)


class FakeEvidence:
    def __init__(  # noqa: PLR0913 - um parâmetro por cenário
        self,
        *,
        language: str | None = "TypeScript",
        merged: int | Exception = 100,
        harvest: PullRequestHarvest | Exception = _OK_HARVEST,
        structure: StructuralMeasures | Exception = _GOOD,
        fork: bool = False,
        pushed: datetime = datetime(2026, 9, 1, tzinfo=UTC),
        unavailable: bool = False,
    ) -> None:
        self.calls: list[str] = []
        self._cfg = (language, merged, harvest, structure, fork, pushed, unavailable)

    def metadata(self) -> RepositoryMetadata:
        self.calls.append("metadata")
        language, _, _, _, fork, pushed, unavailable = self._cfg
        if unavailable:
            raise RepositoryUnavailable("gone")
        return RepositoryMetadata(RepoId("o", "r"), language, 100, 0, pushed, "main", is_fork=fork)

    def merged_pr_count(self) -> int:
        self.calls.append("t6")
        return _value(self._cfg[1])

    def harvest(self) -> PullRequestHarvest:
        self.calls.append("harvest")
        return _value(self._cfg[2])

    def structure(self) -> StructuralMeasures:
        self.calls.append("structure")
        return _value(self._cfg[3])


def _value[V](item: V | Exception) -> V:
    if isinstance(item, Exception):
        raise item
    return item


def test_full_pass_is_eligible_everywhere() -> None:
    verdict = evaluate_candidate(FakeEvidence(), T)
    assert all(d == (Decision.ELEGIVEL, None) for d in verdict.decisions.values())
    assert verdict.approved
    assert verdict.final


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        (FakeEvidence(language="Go"), "T2"),
        (FakeEvidence(fork=True), "T1"),
        (FakeEvidence(pushed=datetime(2023, 6, 30, tzinfo=UTC)), "T5"),
        (FakeEvidence(merged=19), "T6"),
        (FakeEvidence(harvest=PullRequestHarvest(100, 100, 19)), "A1"),
        (FakeEvidence(harvest=PullRequestHarvest(100, 90, 90)), "A3"),
    ],
)
def test_cheap_failures_reject_every_rq_at_that_criterion(
    evidence: FakeEvidence, expected: str
) -> None:
    verdict = evaluate_candidate(evidence, T)
    assert verdict.decisions[Rq.RQ1] == (Decision.NAO_ELEGIVEL, expected)
    assert not verdict.approved
    assert verdict.final


def test_expensive_steps_are_skipped_after_a_cheap_failure() -> None:
    evidence = FakeEvidence(language="Go")
    evaluate_candidate(evidence, T)
    assert set(evidence.calls) == {"metadata"}  # só os metadados; nada caro foi pedido
    low_t6 = FakeEvidence(merged=5)
    evaluate_candidate(low_t6, T)
    assert "harvest" not in low_t6.calls
    assert "structure" not in low_t6.calls


def test_between_20_and_29_humans_keeps_rq1_but_not_structural_rqs() -> None:
    verdict = evaluate_candidate(FakeEvidence(harvest=PullRequestHarvest(100, 100, 25)), T)
    assert verdict.decisions[Rq.RQ1][0] is Decision.ELEGIVEL
    assert verdict.decisions[Rq.RQ3] == (Decision.NAO_ELEGIVEL, "A1")
    assert verdict.approved


def test_clone_gate_skips_structure_below_30_merged() -> None:
    evidence = FakeEvidence(merged=25, harvest=PullRequestHarvest(25, 25, 25))
    verdict = evaluate_candidate(evidence, T)
    assert "structure" not in evidence.calls
    assert verdict.decisions[Rq.RQ1][0] is Decision.ELEGIVEL
    assert verdict.decisions[Rq.RQ3][0] is Decision.NAO_ELEGIVEL


def test_structure_failure_keeps_rq1_and_rejects_only_that_rq() -> None:
    weak = StructuralMeasures(2, 2, 40, 100, 98, 200, 20, 6)
    verdict = evaluate_candidate(FakeEvidence(structure=weak), T)
    assert verdict.decisions[Rq.RQ1][0] is Decision.ELEGIVEL
    assert verdict.decisions[Rq.RQ3] == (Decision.NAO_ELEGIVEL, "S1")
    assert verdict.decisions[Rq.RQ2] == (Decision.NAO_ELEGIVEL, "S1")


def test_rq2_counts_modules_with_instability_and_rq4_needs_pairs() -> None:
    few_defined = StructuralMeasures(10, 7, 40, 100, 98, 200, 20, 3)
    verdict = evaluate_candidate(FakeEvidence(structure=few_defined), T)
    assert verdict.decisions[Rq.RQ2] == (Decision.NAO_ELEGIVEL, "S1")
    assert verdict.decisions[Rq.RQ3][0] is Decision.ELEGIVEL
    assert verdict.decisions[Rq.RQ4] == (Decision.NAO_ELEGIVEL, "A2")


def test_transient_error_is_falha_not_reprova() -> None:
    verdict = evaluate_candidate(FakeEvidence(merged=TransientError("boom")), T)
    assert verdict.decisions[Rq.RQ1] == (Decision.NAO_DETERMINADO, None)
    assert verdict.outcomes[Rq.RQ1]["T6"].state is CriterionState.FALHA
    assert not verdict.approved
    assert not verdict.final


def test_unavailable_repository_rejects_t1() -> None:
    verdict = evaluate_candidate(FakeEvidence(unavailable=True), T)
    assert verdict.decisions[Rq.RQ1] == (Decision.NAO_ELEGIVEL, "T1")


def test_a_failure_measuring_the_pairs_is_falha_for_the_a2_only() -> None:
    broken = StructuralMeasures(10, 10, 40, 100, 98, 200, 20, None, pair_failure="clone died")

    verdict = evaluate_candidate(FakeEvidence(structure=broken), T)

    a2 = verdict.outcomes[Rq.RQ4]["A2"]
    assert a2.state is CriterionState.FALHA
    assert "clone died" in a2.detail
    assert verdict.outcomes[Rq.RQ4]["S1"].state is CriterionState.PASSA
    assert verdict.outcomes[Rq.RQ4]["S2"].state is CriterionState.PASSA
    assert verdict.decisions[Rq.RQ3][0] is Decision.ELEGIVEL
    assert verdict.decisions[Rq.RQ4][0] is Decision.NAO_DETERMINADO


def test_pairs_not_measured_leave_the_a2_indeterminate_not_rejected() -> None:
    unmeasured = StructuralMeasures(10, 10, 40, 100, 98, 200, 20, None)

    verdict = evaluate_candidate(FakeEvidence(structure=unmeasured), T)

    assert verdict.outcomes[Rq.RQ4]["A2"].state is CriterionState.INDETERMINADO
