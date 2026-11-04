from dataclasses import replace

from revarq.application.snapshot_roster import SnapshotRosterReader
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus


class _Reader[R]:
    def __init__(self, rows: list[R]) -> None:
        self._rows = rows

    def read_all(self) -> list[R]:
        return self._rows


def _roster(name: str) -> RepositoryRecord:
    return RepositoryRecord(
        RepoId(*name.split("/")),
        Member.P1,
        Language.PYTHON,
        RepositoryStatus.STARTER,
        draw_position=1,
    )


def _decision(name: str, rq3: Decision, rq4: Decision) -> FunnelDecisionRecord:
    base = FunnelDecisionRecord(
        position=1,
        repo_id=RepoId(*name.split("/")),
        language=Language.PYTHON,
        rq1=Decision.ELEGIVEL,
        rq2=Decision.NAO_ELEGIVEL,
        rq3=Decision.NAO_ELEGIVEL,
        rq4=Decision.NAO_ELEGIVEL,
        failed_criterion=None,
    )
    return replace(base, rq3=rq3, rq4=rq4)


def test_only_repositories_eligible_for_rq3_or_rq4_keep_their_snapshots() -> None:
    roster = [_roster("a/only-rq1"), _roster("b/rq3"), _roster("c/rq4")]
    decisions = [
        _decision("a/only-rq1", Decision.NAO_ELEGIVEL, Decision.NAO_ELEGIVEL),
        _decision("b/rq3", Decision.ELEGIVEL, Decision.NAO_ELEGIVEL),
        _decision("c/rq4", Decision.NAO_ELEGIVEL, Decision.ELEGIVEL),
    ]

    kept = SnapshotRosterReader(_Reader(roster), _Reader(decisions)).read_all()

    assert [r.repo_id.full_name for r in kept] == ["b/rq3", "c/rq4"]


def test_without_any_decision_the_whole_roster_is_kept() -> None:
    roster = [_roster("a/one"), _roster("b/two")]

    assert SnapshotRosterReader(_Reader(roster), _Reader([])).read_all() == roster
