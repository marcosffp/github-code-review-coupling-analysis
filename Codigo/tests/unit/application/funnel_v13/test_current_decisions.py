from dataclasses import replace

from revarq.application.funnel_v13.current_decisions import CurrentDecisionReader
from revarq.domain.funnel.records import CRITERION_VERSION, FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId


class _Reader:
    def __init__(self, rows: list[FunnelDecisionRecord]) -> None:
        self._rows = rows

    def read_all(self) -> list[FunnelDecisionRecord]:
        return self._rows


def test_only_decisions_of_the_current_criterion_version_are_read() -> None:
    current = FunnelDecisionRecord(
        RepoId("a", "b"), Language.PYTHON, 1, Decision.ELEGIVEL, Decision.ELEGIVEL,
        Decision.ELEGIVEL, Decision.ELEGIVEL, None,
    )  # fmt: skip
    old = replace(current, criterion_version="v0.9.0", rq1=Decision.NAO_ELEGIVEL)

    assert current.criterion_version == CRITERION_VERSION
    assert CurrentDecisionReader(_Reader([old, current])).read_all() == [current]


def test_decisions_made_before_t7_stay_stored_but_are_not_the_current_ones() -> None:
    previous = FunnelDecisionRecord(
        RepoId("a", "b"), Language.PYTHON, 1, Decision.ELEGIVEL, Decision.ELEGIVEL,
        Decision.ELEGIVEL, Decision.ELEGIVEL, None, criterion_version="v1.3.0",
    )  # fmt: skip
    rows = [previous]

    assert str(CRITERION_VERSION) != "v1.3.0"  # a regra da idade mínima mudou a versão do critério
    assert CurrentDecisionReader(_Reader(rows)).read_all() == []  # reavaliada, não herdada
    assert rows == [previous]  # e a decisão antiga continua rastreável
