"""O percurso com um avaliador falso: parada por prefixo, passe final, roster parcial."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta

import pytest

from revarq.adapters.github.http.token_pool import PoolLanes, TokenPool
from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.funnel_v13.evaluator import CandidateVerdict
from revarq.application.funnel_v13.walk import (
    FunnelWalk,
    Split,
    WalkStores,
    without_duplicates,
)
from revarq.application.lane_scheduler import LaneScheduler
from revarq.application.stage_options import StageOptions
from revarq.domain.errors import ContractViolation, TokenUnavailable
from revarq.domain.funnel.eligibility import REQUIRED_CRITERIA, decide
from revarq.domain.funnel.events import FunnelEventRecord
from revarq.domain.funnel.global_order import global_order
from revarq.domain.funnel.records import (
    CriterionEvaluationRecord,
    FunnelDecisionRecord,
)
from revarq.domain.funnel.states import CriterionOutcome, CriterionState, Decision, Rq
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.run_stamp import UNKNOWN_STAMP, RunStamp
from revarq.domain.rules.hash_partition import hash_slot, split_by_hash
from revarq.domain.rules.round_robin import split_round_robin
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords

_SEED = 42
_MEMBERS = (Member.P1, Member.P2)


def _repos(count: int) -> tuple[RepoId, ...]:
    return tuple(RepoId("acme", f"r{n:02d}") for n in range(count))


def _verdict(state: CriterionState) -> CandidateVerdict:
    """Todos os critérios no mesmo estado (PASSA aprova; REPROVA rejeita; FALHA fica retentável)."""
    outcomes: dict[Rq, dict[str, CriterionOutcome]] = {
        rq: {code: CriterionOutcome(code, state, state.value) for code in codes}
        for rq, codes in REQUIRED_CRITERIA.items()
    }
    decisions = {rq: decide(rq, per_rq) for rq, per_rq in outcomes.items()}
    return CandidateVerdict(outcomes, decisions)


def _rq1_only_verdict() -> CandidateVerdict:
    """Elegível à RQ1 e reprovado no S1 das RQs estruturais (RQ2 a RQ4): não é aprovado."""
    outcomes: dict[Rq, dict[str, CriterionOutcome]] = {
        rq: {code: CriterionOutcome(code, CriterionState.PASSA, "PASSA") for code in codes}
        for rq, codes in REQUIRED_CRITERIA.items()
    }
    for rq in (Rq.RQ2, Rq.RQ3, Rq.RQ4):
        outcomes[rq]["S1"] = CriterionOutcome("S1", CriterionState.REPROVA, "REPROVA")
    decisions = {rq: decide(rq, per_rq) for rq, per_rq in outcomes.items()}
    return CandidateVerdict(outcomes, decisions)


class _Harness:
    def __init__(  # noqa: PLR0913, PLR0917 - um parâmetro por cenário do percurso
        self,
        states: Mapping[str, list[CriterionState]],
        target: int,
        split: Split | None = None,
        stamp: RunStamp = UNKNOWN_STAMP,
        rq1_only: frozenset[str] = frozenset(),
        batch_floor: int = 1,
    ) -> None:
        self.calls: list[str] = []
        self.rq1_only = rq1_only
        self.states = {name: list(items) for name, items in states.items()}
        self.decisions: InMemoryRecords[FunnelDecisionRecord] = InMemoryRecords()
        self.rosters = {member: InMemoryRecords[RepositoryRecord]() for member in _MEMBERS}
        progress_rows: InMemoryRecords[object] = InMemoryRecords()
        clock = FakeClock(datetime(2026, 10, 24, tzinfo=UTC))
        self.evaluations: InMemoryRecords[CriterionEvaluationRecord] = InMemoryRecords()
        self.events: InMemoryRecords[FunnelEventRecord] = InMemoryRecords()
        stores = WalkStores(
            self.decisions,
            self.decisions,
            self.evaluations,
            self.events,
            self.events,
            self.rosters,
        )
        self.walk = FunnelWalk(
            lambda: [{Language.PYTHON: _repos(len(self.states))}],
            self._evaluate,
            stores,
            RecordProgressStore(progress_rows, progress_rows, clock),  # type: ignore[arg-type]
            FakeRunLogger(),
            seed=_SEED,
            target=target,
            members=_MEMBERS,
            now=clock.now,
            split=split_round_robin if split is None else split,
            stamp=stamp,
            batch_floor=batch_floor,
        )

    def _evaluate(self, repo: RepoId, language: Language) -> CandidateVerdict:
        self.calls.append(repo.name)
        if repo.name in self.rq1_only:
            return _rq1_only_verdict()
        queue = self.states[repo.name]
        state = queue.pop(0) if len(queue) > 1 else queue[0]
        return _verdict(state)

    def run(self) -> None:
        self.walk.run(StageOptions())

    def roster(self) -> set[str]:
        return {r.repo_id.name for rows in self.rosters.values() for r in rows.read_all()}


def _all(state: CriterionState, count: int) -> dict[str, list[CriterionState]]:
    return {repo.name: [state] for repo in _repos(count)}


def test_the_walk_stops_at_the_smallest_prefix_with_the_target_approved() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 10), target=3)

    harness.run()

    order = [repo.name for repo in _ordered(10)]
    assert harness.roster() == set(order[:3])
    assert harness.calls == order[:3]  # nenhum candidato além do prefixo foi avaliado


def _ordered(count: int) -> list[RepoId]:
    by_value = {repo.value: repo for repo in _repos(count)}
    return [by_value[value] for value in global_order(_SEED, by_value)]


def test_rejected_candidates_are_skipped_and_the_next_ones_fill_the_target() -> None:
    order = [repo.name for repo in _ordered(8)]
    states = _all(CriterionState.PASSA, 8)
    states[order[0]] = [CriterionState.REPROVA]
    states[order[2]] = [CriterionState.REPROVA]
    harness = _Harness(states, target=3)

    harness.run()

    assert harness.roster() == {order[1], order[3], order[4]}
    assert harness.calls == order[:5]


def test_a_failure_in_the_prefix_is_retried_once_and_can_still_approve() -> None:
    order = [repo.name for repo in _ordered(6)]
    states = _all(CriterionState.PASSA, 6)
    states[order[1]] = [CriterionState.FALHA, CriterionState.PASSA]  # cai na 1ª, passa na 2ª
    harness = _Harness(states, target=3)

    harness.run()

    assert order[1] in harness.roster()
    assert harness.calls.count(order[1]) == 2


def test_a_failure_that_persists_leaves_the_prefix_without_being_approved() -> None:
    order = [repo.name for repo in _ordered(6)]
    states = _all(CriterionState.PASSA, 6)
    states[order[1]] = [CriterionState.FALHA]
    harness = _Harness(states, target=3)

    harness.run()

    assert order[1] not in harness.roster()
    assert harness.calls.count(order[1]) == 2  # a original e o passe final, e não mais
    stored = {d.repo_id.name: d for d in harness.decisions.read_all()}
    assert stored[order[1]].persistent_failure
    assert len(harness.roster()) == 3


def test_the_walk_does_not_touch_candidates_after_the_prefix_for_the_final_pass() -> None:
    order = [repo.name for repo in _ordered(8)]
    states = _all(CriterionState.PASSA, 8)
    states[order[5]] = [CriterionState.FALHA]  # fora do prefixo de 3 aprovados
    harness = _Harness(states, target=3)

    harness.run()

    assert order[5] not in harness.calls


def test_an_exhausted_list_is_not_an_error_and_keeps_every_approved() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 4), target=10)

    harness.run()

    assert len(harness.roster()) == 4


def test_an_exhausted_list_still_gives_the_failed_ones_a_last_chance() -> None:
    states = _all(CriterionState.PASSA, 4)
    states["r02"] = [CriterionState.FALHA, CriterionState.PASSA]
    harness = _Harness(states, target=10)

    harness.run()

    assert harness.roster() == {"r00", "r01", "r02", "r03"}


def test_a_second_run_does_not_evaluate_again_what_was_decided() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 6), target=3)
    harness.run()
    first = list(harness.calls)

    harness.run()

    assert harness.calls == first


def _stamp(digest: str) -> RunStamp:
    return RunStamp("exec", "run", "abc123", True, digest)


def test_resuming_a_data_folder_saved_under_another_configuration_is_refused() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 6), target=3, stamp=_stamp("hash-antigo"))
    harness.run()
    resumed = _Harness(_all(CriterionState.PASSA, 6), target=3, stamp=_stamp("hash-novo"))
    resumed.decisions.overwrite(harness.decisions.read_all())

    with pytest.raises(ContractViolation, match="different configurations"):
        resumed.run()

    assert resumed.calls == []  # nada foi avaliado com o critério novo sobre o dado velho


def test_resuming_under_the_same_configuration_is_allowed() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 6), target=3, stamp=_stamp("hash"))
    harness.run()

    harness.run()


def test_the_target_must_be_positive() -> None:
    with pytest.raises(Exception, match="target"):
        _Harness(_all(CriterionState.PASSA, 2), target=0)


def test_decision_is_recorded_for_every_rq() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 3), target=1)
    harness.run()

    record = harness.decisions.read_all()[0]

    assert (record.rq1, record.rq2, record.rq3, record.rq4) == (Decision.ELEGIVEL,) * 4


def test_only_the_criteria_that_decide_each_rq_are_written_as_evaluation_rows() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 3), target=1)
    evaluations: InMemoryRecords[CriterionEvaluationRecord] = harness.evaluations
    harness.run()

    rows = evaluations.read_all()
    by_rq: dict[Rq, set[str]] = {}
    for row in rows:
        by_rq.setdefault(row.rq, set()).add(row.criterion)

    assert by_rq == {rq: set(codes) for rq, codes in REQUIRED_CRITERIA.items()}


def _record(
    name: str, position: int, database_id: int | None, rq1: Decision
) -> FunnelDecisionRecord:
    return FunnelDecisionRecord(
        RepoId("acme", name), Language.PYTHON, position, rq1, rq1, rq1, rq1, None, 1, database_id
    )


def test_two_names_with_the_same_numeric_id_keep_only_the_earliest_position() -> None:
    records = [
        _record("renamed", 7, 99, Decision.ELEGIVEL),
        _record("original", 3, 99, Decision.ELEGIVEL),
        _record("other", 5, 100, Decision.ELEGIVEL),
        _record("unknown-id", 6, None, Decision.ELEGIVEL),
    ]

    effective = without_duplicates(records)

    assert effective[RepoId("acme", "original")].approved
    assert not effective[RepoId("acme", "renamed")].approved
    assert effective[RepoId("acme", "renamed")].failed_criterion == "T1"
    assert effective[RepoId("acme", "other")].approved
    assert effective[RepoId("acme", "unknown-id")].approved


def test_the_result_does_not_depend_on_the_order_the_records_arrived() -> None:
    records = [_record("a", 1, 5, Decision.ELEGIVEL), _record("b", 2, 5, Decision.ELEGIVEL)]

    forward = without_duplicates(records)
    backward = without_duplicates(list(reversed(records)))

    assert {k: v.approved for k, v in forward.items()} == {
        k: v.approved for k, v in backward.items()
    }


def test_the_hash_split_gives_each_approved_repository_to_its_hash_member() -> None:
    def by_hash(
        items: Sequence[FunnelDecisionRecord], members: Sequence[Member]
    ) -> dict[Member, list[FunnelDecisionRecord]]:
        return split_by_hash(items, members, "salt", lambda record: record.repo_id.value)

    harness = _Harness(_all(CriterionState.PASSA, 12), target=12, split=by_hash)

    harness.run()

    for member, rows in harness.rosters.items():
        for row in rows.read_all():
            expected = _MEMBERS[hash_slot("salt", row.repo_id.value, len(_MEMBERS))]
            assert member == expected
    assert len(harness.roster()) == 12


class _LaneHarness(_Harness):
    """O mesmo percurso, mas com o coordenador de pistas e dois tokens."""

    def __init__(self, target: int, exhaust_first: bool) -> None:
        super().__init__(_all(CriterionState.PASSA, 12), target)
        self.pool = TokenPool(["tok-a", "tok-b"])
        self.tokens_used: list[str | None] = []
        self._exhaust_first = exhaust_first
        self._unavailable = TokenUnavailable
        self._timedelta = timedelta
        clock = FakeClock(datetime(2026, 10, 24, tzinfo=UTC))
        self._clock = clock
        scheduler = LaneScheduler(
            PoolLanes(self.pool), clock, _Sleeper(clock), FakeRunLogger(), max_lanes=2
        )
        self.walk._lane_scheduler = lambda jobs: scheduler

    def _evaluate(self, repo: RepoId, language: Language) -> CandidateVerdict:
        token = self.pool.bound_token()
        if self._exhaust_first and not self.calls and token is not None:
            self._exhaust_first = False
            until = self._clock.now() + self._timedelta(minutes=45)
            self.pool.cool(token, until, "graphql points limit exhausted")
            raise self._unavailable("x", "exhausted", until)
        self.tokens_used.append(token)
        return super()._evaluate(repo, language)


class _Sleeper:
    def __init__(self, clock: FakeClock) -> None:
        self._clock = clock

    def sleep(self, seconds: float) -> None:
        self._clock.advance(seconds)


def test_a_token_that_runs_out_mid_walk_hands_its_candidate_to_the_other_lane() -> None:
    harness = _LaneHarness(target=4, exhaust_first=True)

    harness.walk.run(StageOptions(jobs=2))

    order = [repo.name for repo in _ordered(12)]
    assert sorted(harness.calls) == sorted(order[:4])  # cada candidato avaliado uma só vez
    assert len(harness.calls) == len(set(harness.calls))
    assert harness.roster() == set(order[:4])


def test_with_lanes_the_roster_is_the_same_as_the_serial_one() -> None:
    serial = _Harness(_all(CriterionState.PASSA, 12), target=4)
    serial.run()
    lanes = _LaneHarness(target=4, exhaust_first=False)

    lanes.walk.run(StageOptions(jobs=2))

    assert lanes.roster() == serial.roster()


def test_the_final_pass_also_runs_on_the_lanes_and_evaluates_each_retry_once() -> None:
    harness = _LaneHarness(target=4, exhaust_first=False)
    flaky = [repo.name for repo in _ordered(12)[:3]]  # três falhas seguidas: abaixo do fail-fast
    for name in flaky:
        harness.states[name] = [CriterionState.FALHA, CriterionState.PASSA]

    harness.walk.run(StageOptions(jobs=2))

    # `bound_token()` exige pista: um passe final serial falharia aqui
    assert sorted(name for name in harness.calls if name in flaky) == sorted(flaky * 2)
    assert harness.roster() == {repo.name for repo in _ordered(12)[:4]}
    assert all(token is not None for token in harness.tokens_used)


def test_a_crash_while_writing_the_decision_leaves_the_evaluations_and_no_decision() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 3), target=1)

    def crash(*_args: object, **_kwargs: object) -> None:
        raise OSError("disk full")

    harness.decisions.replace_matching = crash  # type: ignore[method-assign]

    with pytest.raises(OSError, match="disk full"):
        harness.run()

    assert harness.evaluations.read_all()  # avaliações (e eventos) já estavam gravadas
    assert harness.decisions.read_all() == []  # sem decisão, a retomada refaz a unidade


def test_reaching_the_target_in_rq1_alone_does_not_stop_the_walk() -> None:
    order = [repo.name for repo in _ordered(10)]
    harness = _Harness(_all(CriterionState.PASSA, 10), target=3, rq1_only=frozenset(order[:5]))

    harness.run()

    # os 5 primeiros são elegíveis à RQ1 e só a ela: a RQ1 chegaria à meta (3) e a coleta pararia,
    # mas a meta é a RQ4, então o percurso segue até achar 3 aprovados de verdade
    assert harness.calls == order[:8]
    assert harness.roster() == set(order[5:8])


def test_no_rq1_only_repository_enters_the_roster() -> None:
    order = [repo.name for repo in _ordered(6)]
    harness = _Harness(_all(CriterionState.PASSA, 6), target=2, rq1_only=frozenset(order[:2]))

    harness.run()

    assert not harness.roster() & set(order[:2])
    assert harness.roster() == set(order[2:4])


def test_a_batch_floor_may_go_past_the_prefix_but_the_roster_is_still_the_prefix() -> None:
    harness = _Harness(_all(CriterionState.PASSA, 10), target=3, batch_floor=100)

    harness.run()

    order = [repo.name for repo in _ordered(10)]
    assert harness.calls == order  # o lote mínimo avaliou além do prefixo...
    assert harness.roster() == set(order[:3])  # ...mas só o prefixo entra no roster


def test_the_batch_floor_does_not_change_which_repositories_are_selected() -> None:
    order = [repo.name for repo in _ordered(12)]
    states = _all(CriterionState.PASSA, 12)
    states[order[1]] = [CriterionState.REPROVA]
    selected = []
    for floor in (1, 4, 100):
        harness = _Harness(states, target=4, batch_floor=floor)
        harness.run()
        selected.append(harness.roster())

    assert selected[0] == selected[1] == selected[2] == {order[0], order[2], order[3], order[4]}


def test_the_batch_floor_must_be_positive() -> None:
    with pytest.raises(ContractViolation):
        _Harness(_all(CriterionState.PASSA, 3), target=1, batch_floor=0)
