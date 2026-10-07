import logging
import threading

import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.adapters.synchronized import SynchronizedProgressStore, SynchronizedRunLogger
from revarq.application.skip_policy import SkipCompletedUnits, SkipNothing, SkipPolicy
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation, PermanentError, TransientError
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords

_STAGE = "collect-prs"
_TIMEOUT = 5.0
_JOIN = 30.0


class _Rig:
    """Casos de uso reais com progresso e log sincronizados, como na execução paralela."""

    def __init__(self, max_workers: int, policy: SkipPolicy | None = None) -> None:
        records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = SynchronizedProgressStore(
            RecordProgressStore(records, records, FakeClock())
        )
        self.logger = FakeRunLogger()
        chosen = policy if policy is not None else SkipCompletedUnits(self.progress)
        self.runner = UnitOfWorkRunner(
            _STAGE,
            self.progress,
            chosen,
            SynchronizedRunLogger(self.logger),
            max_workers=max_workers,
        )


def _group_of_first_letter(unit: str) -> str:
    return unit[0]


def test_two_groups_really_run_at_the_same_time() -> None:
    rig = _Rig(max_workers=2)
    meeting = threading.Barrier(2, timeout=_TIMEOUT)

    def _work(unit: str) -> None:
        meeting.wait()

    summary = rig.runner.run(["a", "b"], _work)

    assert summary == RunSummary(completed=("a", "b"), skipped=(), failed=())


def test_units_of_the_same_group_never_overlap_and_keep_their_order() -> None:
    rig = _Rig(max_workers=2)
    groups_meet = threading.Barrier(2, timeout=_TIMEOUT)
    b_done = threading.Event()
    finished = {"a": 0, "b": 0}  # uma chave por grupo, cada uma mexida por um só worker
    seen: dict[str, list[str]] = {"a": [], "b": []}
    units = [f"{letter}{number}" for number in range(4) for letter in "ab"]

    def _work(unit: str) -> None:
        group, position = unit[0], int(unit[1])
        if position == 0:
            groups_meet.wait()  # os dois grupos estão rodando juntos
        if unit == "a0":
            # segura a primeira unidade de "a" até "b" terminar tudo: se "a1" pudesse
            # começar em outro worker, começaria agora, com "a0" ainda em andamento
            assert b_done.wait(timeout=_TIMEOUT)
        # a unidade anterior do grupo já terminou por inteiro: nada se sobrepõe e a ordem vale
        assert finished[group] == position, f"{unit} started before its predecessor finished"
        seen[group].append(unit)
        finished[group] += 1
        if unit == "b3":
            b_done.set()

    summary = rig.runner.run(units, _work, group_of=_group_of_first_letter)

    assert seen == {letter: [f"{letter}{number}" for number in range(4)] for letter in "ab"}
    assert summary.completed == tuple(units)


def test_at_most_max_workers_groups_run_at_once() -> None:
    rig = _Rig(max_workers=2)
    pair_enters = threading.Barrier(2, timeout=_TIMEOUT)
    pair_leaves = threading.Barrier(2, timeout=_TIMEOUT)
    guard = threading.Lock()
    inside = 0
    peak = 0
    threads: set[int] = set()

    def _work(unit: str) -> None:
        nonlocal inside, peak
        with guard:
            inside += 1
            peak = max(peak, inside)
            threads.add(threading.get_ident())
        pair_enters.wait()  # segura o par dentro ao mesmo tempo...
        pair_leaves.wait()  # ...e só o solta junto, dando tempo de um terceiro (errado) entrar
        with guard:
            inside -= 1

    summary = rig.runner.run([f"u{number}" for number in range(6)], _work)

    assert summary.completed == tuple(f"u{number}" for number in range(6))
    assert peak == 2  # dois grupos juntos (as barreiras provam), nunca três
    assert len(threads) <= 2


def test_summary_follows_input_order_even_when_completion_is_reversed() -> None:
    rig = _Rig(max_workers=2)
    second_done = threading.Event()
    finished: list[str] = []

    def _work(unit: str) -> None:
        if unit == "first":
            assert second_done.wait(timeout=_TIMEOUT)
        finished.append(unit)
        if unit == "second":
            second_done.set()

    summary = rig.runner.run(["first", "second"], _work)

    assert finished == ["second", "first"]
    assert summary.completed == ("first", "second")


def test_unit_failures_do_not_stop_the_other_units() -> None:
    rig = _Rig(max_workers=3)

    def _work(unit: str) -> None:
        if unit == "transient":
            raise TransientError("HTTP 502")
        if unit == "permanent":
            raise PermanentError("HTTP 404")

    summary = rig.runner.run(["ok1", "transient", "ok2", "permanent", "ok3"], _work)

    assert summary == RunSummary(
        completed=("ok1", "ok2", "ok3"), skipped=(), failed=("transient", "permanent")
    )
    assert rig.progress.status_of(_STAGE, "permanent") is ProgressStatus.FAILURE
    assert sorted(rig.logger.failures) == [("permanent", "HTTP 404"), ("transient", "HTTP 502")]


def test_skip_is_decided_in_the_calling_thread_before_dispatch() -> None:
    caller = threading.get_ident()
    deciders: list[int] = []
    executed: list[str] = []

    class _Policy:
        def should_skip(self, stage: str, unit: str) -> bool:
            deciders.append(threading.get_ident())
            return unit == "done"

    rig = _Rig(max_workers=2, policy=_Policy())

    summary = rig.runner.run(["done", "todo"], executed.append)

    assert deciders == [caller, caller]
    assert executed == ["todo"]
    assert summary == RunSummary(completed=("todo",), skipped=("done",), failed=())


def test_duplicate_units_run_once_in_the_parallel_path() -> None:
    rig = _Rig(max_workers=2, policy=SkipNothing())
    executed: list[str] = []

    summary = rig.runner.run(["a", "a", "b", "a"], executed.append)

    assert sorted(executed) == ["a", "b"]
    assert summary.completed == ("a", "b")


def test_unexpected_error_aborts_the_group_and_new_groups_but_lets_running_ones_finish() -> None:
    rig = _Rig(max_workers=2, policy=SkipNothing())
    b_running = threading.Event()
    abort_announced = threading.Event()
    started: list[str] = []

    class _AbortWatcher(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            if "aborting" in record.getMessage():
                abort_announced.set()

    def _work(unit: str) -> None:
        started.append(unit)
        if unit == "a1":
            assert b_running.wait(timeout=_TIMEOUT)
            raise ContractViolation("bad data")
        if unit == "b1":
            b_running.set()
            # só segue depois que o executor marcou o aborto: b2, c1 e d1 não podem começar
            assert abort_announced.wait(timeout=_TIMEOUT)

    watcher = _AbortWatcher()
    technical_log = logging.getLogger("revarq.unit_of_work")
    technical_log.addHandler(watcher)
    try:
        with pytest.raises(ContractViolation, match="bad data"):
            rig.runner.run(
                ["a1", "a2", "b1", "b2", "c1", "d1"], _work, group_of=_group_of_first_letter
            )
    finally:
        technical_log.removeHandler(watcher)

    assert sorted(started) == ["a1", "b1"]
    assert rig.progress.status_of(_STAGE, "b1") is ProgressStatus.OK
    for never_started in ("a2", "b2", "c1", "d1"):
        assert rig.progress.status_of(_STAGE, never_started) is None


def test_first_error_in_input_order_is_the_one_raised() -> None:
    rig = _Rig(max_workers=2, policy=SkipNothing())
    both_running = threading.Barrier(2, timeout=_TIMEOUT)
    second_raised = threading.Event()

    def _work(unit: str) -> None:
        both_running.wait()
        if unit == "second":
            second_raised.set()
            raise ContractViolation("error from second")
        # o erro de "second" acontece antes no tempo, mas "first" vem antes na entrada
        assert second_raised.wait(timeout=_TIMEOUT)
        raise ContractViolation("error from first")

    with pytest.raises(ContractViolation, match="error from first"):
        rig.runner.run(["first", "second"], _work)


def test_checkpoint_failure_aborts_the_parallel_stage() -> None:
    class _BrokenProgress:
        def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
            return None

        def mark(
            self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
        ) -> None:
            raise OSError("disk full")

    runner = UnitOfWorkRunner(
        _STAGE, _BrokenProgress(), SkipNothing(), FakeRunLogger(), max_workers=2
    )

    with pytest.raises(OSError, match="disk full"):
        runner.run(["a", "b"], lambda unit: None)


@pytest.mark.parametrize("max_workers", [0, -1])
def test_max_workers_below_one_is_rejected(max_workers: int) -> None:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    progress = RecordProgressStore(records, records, FakeClock())

    with pytest.raises(ContractViolation):
        UnitOfWorkRunner(_STAGE, progress, SkipNothing(), FakeRunLogger(), max_workers=max_workers)


def _scenario(runner: UnitOfWorkRunner, executed: list[str]) -> RunSummary:
    def _work(unit: str) -> None:
        executed.append(unit)
        if unit.startswith("t"):
            raise TransientError("HTTP 502")

    return runner.run(["a1", "t1", "b1", "a2", "a1", "t2"], _work, group_of=_group_of_first_letter)


@pytest.mark.parametrize("max_workers", [1, 4])
def test_summary_and_checkpoints_do_not_depend_on_max_workers(max_workers: int) -> None:
    baseline = _Rig(max_workers=1, policy=SkipNothing())
    candidate = _Rig(max_workers=max_workers, policy=SkipNothing())
    baseline_executed: list[str] = []
    candidate_executed: list[str] = []

    expected = _scenario(baseline.runner, baseline_executed)
    actual = _scenario(candidate.runner, candidate_executed)

    assert actual == expected
    assert sorted(candidate_executed) == sorted(baseline_executed)
    for unit in ("a1", "t1", "b1", "a2", "t2"):
        assert candidate.progress.status_of(_STAGE, unit) is baseline.progress.status_of(
            _STAGE, unit
        )
    assert sorted(candidate.logger.failures) == sorted(baseline.logger.failures)


def test_max_workers_one_interleaves_skip_decisions_with_work_like_before() -> None:
    order: list[str] = []

    class _Policy:
        def should_skip(self, stage: str, unit: str) -> bool:
            order.append(f"skip?{unit}")
            return False

    rig = _Rig(max_workers=1, policy=_Policy())

    rig.runner.run(["a", "b"], lambda unit: order.append(f"work {unit}"))

    assert order == ["skip?a", "work a", "skip?b", "work b"]


def test_timing_hook_is_called_for_every_unit_in_the_parallel_path() -> None:
    timings: list[tuple[str, str, str]] = []

    class _TimedLogger(FakeRunLogger):
        def timing(self, stage: str, unit: str, status: str, seconds: float) -> None:
            assert seconds >= 0
            timings.append((stage, unit, status))

    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    progress = SynchronizedProgressStore(RecordProgressStore(records, records, FakeClock()))
    runner = UnitOfWorkRunner(
        _STAGE, progress, SkipNothing(), SynchronizedRunLogger(_TimedLogger()), max_workers=2
    )

    def _work(unit: str) -> None:
        if unit == "bad":
            raise PermanentError("HTTP 404")

    runner.run(["ok", "bad"], _work)

    assert sorted(timings) == [(_STAGE, "bad", "failed"), (_STAGE, "ok", "completed")]
