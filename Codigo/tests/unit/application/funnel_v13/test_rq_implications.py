"""A meta na RQ4 só vale se ela implicar a RQ3 e a RQ1: propriedade sobre o avaliador real."""

import random
from datetime import UTC, datetime

from revarq.application.funnel_v13.evaluator import evaluate_candidate
from revarq.application.funnel_v13.evidence import PullRequestHarvest, StructuralMeasures
from revarq.domain.funnel.states import Decision, Rq
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from tests.unit.application.funnel_v13.test_evaluator import FakeEvidence

_E = Decision.ELEGIVEL
_THRESHOLDS = FunnelV13Thresholds()
_CASES = 4000


def _random_evidence(rnd: random.Random) -> FakeEvidence:
    merged = rnd.choice([0, 5, 19, 20, 25, 29, 30, 31, 60, 300])
    total = max(0, merged - rnd.choice([0, 0, 3]))
    humans = rnd.randint(0, total) if rnd.random() < 0.8 else total
    readable = max(0, total - rnd.choice([0, 0, 0, 1, 2, total // 5]))
    production = rnd.choice([0, 0, 10, 60, 300])
    modules = rnd.choice([0, 1, 2, 3, 5, 7, 8, 9, 20])
    edges = rnd.choice([0, 20, 100])
    structure = StructuralMeasures(
        modules,
        rnd.choice([None, rnd.randint(0, modules)]),
        rnd.choice([0, 3, 9, 10, 11, 50]),
        production,
        rnd.randint(0, production),
        edges,
        rnd.randint(0, edges),
        rnd.choice([None, None, 0, 3, 4, 5, 9]),
        failure=rnd.choice([None] * 8 + ["boom"]),
        pair_failure=rnd.choice([None] * 8 + ["pairs"]),
    )
    return FakeEvidence(
        language=rnd.choice(["TypeScript", "Python", "Go", None]),
        merged=merged,
        harvest=PullRequestHarvest(total, readable, humans),
        structure=structure,
        fork=rnd.random() < 0.05,
        pushed=rnd.choice([datetime(2026, 1, 1, tzinfo=UTC), datetime(2022, 1, 1, tzinfo=UTC)]),
    )


def test_eligibility_for_rq4_implies_rq3_and_rq3_and_rq2_imply_rq1() -> None:
    rnd = random.Random(11)
    approved = 0
    for _ in range(_CASES):
        verdict = evaluate_candidate(_random_evidence(rnd), _THRESHOLDS)
        eligible = {rq: verdict.decisions[rq][0] is _E for rq in Rq}
        if eligible[Rq.RQ4]:
            assert eligible[Rq.RQ3], "RQ4 sem RQ3"
        if eligible[Rq.RQ3]:
            assert eligible[Rq.RQ1], "RQ3 sem RQ1"
        if eligible[Rq.RQ2]:
            assert eligible[Rq.RQ1], "RQ2 sem RQ1"
        assert verdict.approved == eligible[Rq.RQ4]
        approved += verdict.approved
    assert approved > 0  # a propriedade não é vazia: há candidatos aprovados no sorteio
