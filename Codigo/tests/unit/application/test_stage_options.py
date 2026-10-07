import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.skip_policy import SkipCompletedUnits, SkipNothing
from revarq.application.stage_options import StageOptions
from revarq.domain.errors import ContractViolation
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_clock import FakeClock
from tests.fakes.in_memory_records import InMemoryRecords

_A = RepoId("octo", "alpha")
_B = RepoId("octo", "beta")


def _progress() -> RecordProgressStore:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    return RecordProgressStore(records, records, FakeClock())


def test_defaults_select_everything_without_force() -> None:
    options = StageOptions()

    assert options.only == frozenset()
    assert options.force is False
    assert options.jobs == 1
    assert options.selects(_A) is True


def test_selects_only_listed_repositories() -> None:
    options = StageOptions(only=frozenset({_A}))

    assert options.selects(_A) is True
    assert options.selects(_B) is False


def test_skip_policy_resumes_by_default() -> None:
    progress = _progress()
    progress.mark("stage", "unit", ProgressStatus.OK)

    policy = StageOptions().skip_policy(progress)

    assert isinstance(policy, SkipCompletedUnits)
    assert policy.should_skip("stage", "unit") is True


def test_skip_policy_with_force_never_skips() -> None:
    progress = _progress()
    progress.mark("stage", "unit", ProgressStatus.OK)

    policy = StageOptions(force=True).skip_policy(progress)

    assert isinstance(policy, SkipNothing)
    assert policy.should_skip("stage", "unit") is False


@pytest.mark.parametrize("jobs", [1, 4, 32])
def test_jobs_accepts_the_valid_range(jobs: int) -> None:
    assert StageOptions(jobs=jobs).jobs == jobs


@pytest.mark.parametrize("jobs", [0, -1, 33, True])
def test_jobs_outside_the_range_is_rejected(jobs: int) -> None:
    with pytest.raises(ContractViolation, match=r"jobs"):
        StageOptions(jobs=jobs)
