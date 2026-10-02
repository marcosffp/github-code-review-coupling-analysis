from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.skip_policy import SkipCompletedUnits, SkipNothing, SkipPolicy
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.fake_clock import FakeClock
from tests.fakes.in_memory_records import InMemoryRecords


def _progress() -> RecordProgressStore:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    return RecordProgressStore(records, records, FakeClock())


def test_resume_policy_skips_only_completed_units() -> None:
    progress = _progress()
    progress.mark("stage", "done", ProgressStatus.OK)
    progress.mark("stage", "broken", ProgressStatus.FAILURE, "boom")
    policy: SkipPolicy = SkipCompletedUnits(progress)

    assert policy.should_skip("stage", "done") is True
    assert policy.should_skip("stage", "broken") is False
    assert policy.should_skip("stage", "new") is False


def test_force_policy_never_skips() -> None:
    policy: SkipPolicy = SkipNothing()

    assert policy.should_skip("stage", "done") is False
