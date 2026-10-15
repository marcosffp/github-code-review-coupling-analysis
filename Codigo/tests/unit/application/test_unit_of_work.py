import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.skip_policy import SkipCompletedUnits, SkipNothing, SkipPolicy
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation, PermanentError, TransientError
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords

_STAGE = "collect-prs"


class _Harness:
    def __init__(self) -> None:
        records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(records, records, FakeClock())
        self.logger = FakeRunLogger()
        self.executed: list[str] = []

    def runner(self, policy: SkipPolicy | None = None) -> UnitOfWorkRunner:
        chosen = policy if policy is not None else SkipCompletedUnits(self.progress)
        return UnitOfWorkRunner(_STAGE, self.progress, chosen, self.logger)

    def work(self, unit: str) -> None:
        self.executed.append(unit)
        if unit == "transient":
            raise TransientError("HTTP 502")
        if unit == "permanent":
            raise PermanentError("HTTP 404")


def test_runs_pending_units_and_marks_them_ok() -> None:
    harness = _Harness()

    summary = harness.runner().run(["a", "b"], harness.work)

    assert summary == RunSummary(completed=("a", "b"), skipped=(), failed=())
    assert harness.progress.status_of(_STAGE, "a") is ProgressStatus.OK


def test_skips_units_already_completed() -> None:
    harness = _Harness()
    harness.progress.mark(_STAGE, "a", ProgressStatus.OK)

    summary = harness.runner().run(["a", "b"], harness.work)

    assert harness.executed == ["b"]
    assert summary.skipped == ("a",)


def test_failures_are_isolated_recorded_and_logged() -> None:
    harness = _Harness()

    summary = harness.runner().run(["transient", "permanent", "ok"], harness.work)

    assert summary.failed == ("transient", "permanent")
    assert summary.completed == ("ok",)
    assert summary.has_failures is True
    assert harness.progress.status_of(_STAGE, "permanent") is ProgressStatus.FAILURE
    assert harness.logger.failures == [("transient", "HTTP 502"), ("permanent", "HTTP 404")]


def test_failed_units_are_retried_on_next_run() -> None:
    harness = _Harness()
    harness.progress.mark(_STAGE, "a", ProgressStatus.FAILURE, "boom")

    summary = harness.runner().run(["a"], harness.work)

    assert summary.completed == ("a",)


def test_force_policy_reruns_completed_units() -> None:
    harness = _Harness()
    harness.progress.mark(_STAGE, "a", ProgressStatus.OK)

    harness.runner(SkipNothing()).run(["a"], harness.work)

    assert harness.executed == ["a"]


def test_contract_violation_aborts_the_stage() -> None:
    harness = _Harness()

    def _broken(unit: str) -> None:
        raise ContractViolation("bad data")

    with pytest.raises(ContractViolation):
        harness.runner().run(["a"], _broken)


def test_interruption_leaves_unit_unmarked() -> None:
    harness = _Harness()

    def _interrupted(unit: str) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        harness.runner().run(["a"], _interrupted)

    assert harness.progress.status_of(_STAGE, "a") is None


def test_duplicate_units_run_once_keeping_order() -> None:
    harness = _Harness()

    summary = harness.runner(SkipNothing()).run(["a", "a", "b"], harness.work)

    assert harness.executed == ["a", "b"]
    assert summary.completed == ("a", "b")


def test_failure_is_logged_before_checkpoint() -> None:
    events: list[str] = []

    class _Progress:
        def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
            return None

        def mark(
            self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
        ) -> None:
            events.append("mark")

    class _Logger:
        def info(self, message: str) -> None:
            events.append("info")

        def warning(self, message: str) -> None:
            events.append("warning")

        def failure(self, unit: str, reason: str) -> None:
            events.append("failure")

    def _failing(unit: str) -> None:
        raise PermanentError("HTTP 404")

    UnitOfWorkRunner(_STAGE, _Progress(), SkipNothing(), _Logger()).run(["a"], _failing)

    assert events == ["failure", "mark"]


def test_checkpoint_failure_aborts_the_stage() -> None:
    class _BrokenProgress:
        def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
            return None

        def mark(
            self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
        ) -> None:
            raise OSError("disk full")

    runner = UnitOfWorkRunner(_STAGE, _BrokenProgress(), SkipNothing(), FakeRunLogger())

    with pytest.raises(OSError, match="disk full"):
        runner.run(["a"], lambda unit: None)
