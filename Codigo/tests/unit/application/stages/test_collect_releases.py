from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.stage_options import StageOptions
from revarq.application.stages.collect_releases import STAGE, CollectReleases
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.tag import Tag
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import FakeReleaseSource
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import Scenario

_COUNT = 6


class _Harness:
    def __init__(self, scenario: Scenario, extra: dict[RepoId, int] | None = None) -> None:
        self.scenario = scenario
        self.repos = [scenario.repo_id, *(extra or {})]
        self.roster = InMemoryRecords(
            RepositoryRecord(repo, Member.P1, Language.PYTHON, RepositoryStatus.STARTER)
            for repo in self.repos
        )
        tags = {scenario.repo_id: scenario.tags}
        for repo, stable in (extra or {}).items():
            tags[repo] = Scenario(stable_tags=stable).tags
        self.source = FakeReleaseSource(tags)
        self.releases: InMemoryRecords[ReleaseRecord] = InMemoryRecords()
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        self.logger = FakeRunLogger()
        self.stage = CollectReleases(
            roster_reader=self.roster,
            release_source=self.source,
            selector=ReleaseSelector(StableTagPolicy(), _COUNT),
            release_count=_COUNT,
            writer=self.releases,
            progress=self.progress,
            logger=self.logger,
        )


def test_writes_r0_to_r5_of_each_accepted_repository() -> None:
    harness = _Harness(Scenario())

    summary = harness.stage.run(StageOptions())

    saved = harness.releases.read_all()
    assert summary.completed == (harness.scenario.repo_id.value,)
    assert [record.release_index for record in saved] == [ReleaseIndex(n) for n in range(6)]
    assert [record.tag for record in saved] == [f"v1.{n}.0" for n in range(6)]


def test_rerun_with_force_does_not_duplicate_records() -> None:
    harness = _Harness(Scenario())

    harness.stage.run(StageOptions())
    harness.stage.run(StageOptions(force=True))

    assert len(harness.releases.read_all()) == _COUNT


def test_resume_skips_completed_units() -> None:
    harness = _Harness(Scenario())

    harness.stage.run(StageOptions())
    summary = harness.stage.run(StageOptions())

    assert summary.skipped == (harness.scenario.repo_id.value,)
    assert harness.source.calls == 1


def test_repository_with_too_few_tags_fails_only_its_unit() -> None:
    few = RepoId("acme", "few")
    harness = _Harness(Scenario(), {few: 4})

    summary = harness.stage.run(StageOptions())

    assert summary.failed == (few.value,)
    assert summary.completed == (harness.scenario.repo_id.value,)
    assert harness.logger.failures[0][0] == few.value
    assert {record.repo_id for record in harness.releases.read_all()} == {harness.scenario.repo_id}


def test_only_limits_the_units() -> None:
    other = RepoId("acme", "other")
    harness = _Harness(Scenario(), {other: 6})

    summary = harness.stage.run(StageOptions(only=frozenset({other})))

    assert summary.completed == (other.value,)


def test_stage_name_is_the_progress_key() -> None:
    harness = _Harness(Scenario())

    harness.stage.run(StageOptions())

    assert STAGE == "collect-releases"
    assert harness.progress.status_of(STAGE, harness.scenario.repo_id.value) is not None


class _BrokenSource:
    def tags(self, repo: RepoId) -> tuple[Tag, ...]:
        raise ContractViolation(f"bad tag data for {repo}")


def test_contract_violation_anywhere_in_the_unit_fails_only_that_unit() -> None:
    harness = _Harness(Scenario())
    harness.stage = CollectReleases(
        roster_reader=harness.roster,
        release_source=_BrokenSource(),
        selector=ReleaseSelector(StableTagPolicy(), _COUNT),
        release_count=_COUNT,
        writer=harness.releases,
        progress=harness.progress,
        logger=harness.logger,
    )

    summary = harness.stage.run(StageOptions())

    assert summary.failed == (harness.scenario.repo_id.value,)
    assert "bad tag data" in harness.logger.failures[0][1]
