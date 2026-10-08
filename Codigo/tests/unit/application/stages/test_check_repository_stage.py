from collections.abc import Iterable, Mapping
from pathlib import Path

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.stage_options import StageOptions
from revarq.application.stages.check_repository import STAGE, CheckRepository
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.errors import PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_local_code import FakeCheckout, FakeExtractor, FakeLayoutDetector
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import MODULES, Scenario

_STARTER = RepositoryStatus.STARTER
_RESERVE = RepositoryStatus.RESERVE
_SCENARIO = Scenario()
_SHA = _SCENARIO.tags[-1].commit_sha  # a última tag estável (v1.5.0) é R5


def _repo(name: str) -> RepoId:
    return RepoId("acme", name)


def _root(name: str) -> Path:
    return Path(f"/fake/{_repo(name)}/{_SHA}")


def _row(
    name: str, status: RepositoryStatus, member: Member = Member.P1, position: int | None = None
) -> RepositoryRecord:
    """Reservas sem posição explícita ficam na primeira posição de reserva (21)."""
    if position is None and status is _RESERVE:
        position = 21
    return RepositoryRecord(_repo(name), member, Language.PYTHON, status, draw_position=position)


def _releases(names: Iterable[str]) -> list[ReleaseRecord]:
    selector = ReleaseSelector(StableTagPolicy(), 6)
    return [rel for name in names for rel in selector.select(_repo(name), _SCENARIO.tags)]


def _tracked_files() -> tuple[str, ...]:
    probe = _SCENARIO.checkout
    return probe.tracked_files(probe.checkout(_SCENARIO.repo_id, _SHA))


class _CountingWriter(InMemoryRecords[RepositoryRecord]):
    def __init__(self, records: Iterable[RepositoryRecord]) -> None:
        super().__init__(records)
        self.overwrites = 0

    def overwrite(self, records: Iterable[RepositoryRecord]) -> None:
        self.overwrites += 1
        super().overwrite(records)


class _Harness:
    def __init__(  # noqa: PLR0913 - um parâmetro por falha que se quer simular
        self,
        rows: list[RepositoryRecord],
        *,
        extractor_failures: Mapping[str, str] | None = None,
        thin_layouts: tuple[str, ...] = (),
        unknown_commits: tuple[str, ...] = (),
        released: Iterable[str] | None = None,
        member: Member = Member.P1,
    ) -> None:
        names = [row.repo_id.name for row in rows]
        self.roster = _CountingWriter(rows)
        self.releases = InMemoryRecords(_releases(names if released is None else released))
        files = _tracked_files()
        self.checkout = FakeCheckout(
            {(_repo(name), _SHA): files for name in names if name not in unknown_commits}
        )
        edges = {_root(name): _SCENARIO.edges_by_sha[_SHA] for name in names}
        failures = {_root(n): PermanentError(why) for n, why in (extractor_failures or {}).items()}
        self.extractor = FakeExtractor(edges, failures=failures)
        self.detector = FakeLayoutDetector(
            {_root(name): _layout(name, thin_layouts) for name in names}
        )
        self.logger = FakeRunLogger()
        self.stage = self.new_stage(member)

    def new_stage(self, member: Member = Member.P1) -> CheckRepository:
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        return CheckRepository(
            roster_reader=self.roster,
            roster_writer=self.roster,
            release_reader=self.releases,
            checkout=self.checkout,
            detector_for=lambda _language: self.detector,
            extractor_for=lambda _language: self.extractor,
            classifier_for=production_files_for,
            thresholds=AcceptanceThresholds(),
            member=member,
            logger=self.logger,
            progress=self.progress,
        )

    def by_name(self) -> dict[str, RepositoryRecord]:
        return {row.repo_id.name: row for row in self.roster.read_all()}


def _layout(name: str, thin: tuple[str, ...]) -> ModuleLayout:
    roots = _SCENARIO.layout.roots
    if name in thin:
        roots = dict(list(roots.items())[:2])
    return ModuleLayout(roots)


def test_every_unchecked_starter_of_the_member_is_checked() -> None:
    harness = _Harness([_row("a", _STARTER), _row("b", _STARTER), _row("c", _STARTER, Member.P2)])

    summary = harness.stage.run(StageOptions())

    rows = harness.by_name()
    assert summary.completed == (_repo("a").value, _repo("b").value)
    assert rows["a"].module_count == len(MODULES)
    assert rows["a"].status is _STARTER
    assert rows["c"].module_count is None
    assert harness.logger.failures == []


def test_failure_promotes_and_checks_the_reserve() -> None:
    rows = [
        _row("a", _STARTER),
        _row("r1", _RESERVE, position=21),
        _row("r2", _RESERVE, position=22),
    ]
    harness = _Harness(rows, extractor_failures={"a": "extractor crashed"})

    summary = harness.stage.run(StageOptions())

    result = harness.by_name()
    assert result["a"].status is RepositoryStatus.EXTRACTOR_FAILURE
    assert result["a"].failed_criteria == ("C12",)
    assert result["r1"].status is _STARTER
    assert result["r1"].module_count == len(MODULES)
    assert result["r2"].status is _RESERVE
    assert summary.completed == (_repo("a").value, _repo("r1").value)
    assert harness.logger.failures == [(_repo("a").value, "C12: extractor crashed")]


def test_too_few_modules_rejects_with_c11() -> None:
    harness = _Harness([_row("a", _STARTER)], thin_layouts=("a",))

    harness.stage.run(StageOptions())

    row = harness.by_name()["a"]
    assert row.status is RepositoryStatus.REJECTED
    assert row.failed_criteria == ("C11",)
    assert row.module_count == 2
    assert harness.logger.failures[0][1].startswith("C11:")


def test_without_a_reserve_the_member_keeps_fewer_starters_and_it_is_logged() -> None:
    harness = _Harness([_row("a", _STARTER), _row("b", _STARTER)], thin_layouts=("a",))

    harness.stage.run(StageOptions())

    rows = harness.by_name()
    starters = [name for name, row in rows.items() if row.status is _STARTER]
    assert starters == ["b"]
    reasons = [reason for _, reason in harness.logger.failures]
    assert any(reason.startswith("C11 (no reserve left):") for reason in reasons)


def test_reserve_of_another_member_is_not_promoted() -> None:
    rows = [_row("a", _STARTER), _row("r", _RESERVE, Member.P2)]
    harness = _Harness(rows, thin_layouts=("a",))

    harness.stage.run(StageOptions())

    assert harness.by_name()["r"].status is _RESERVE


def test_resume_does_not_check_again() -> None:
    harness = _Harness([_row("a", _STARTER), _row("b", _STARTER)])
    harness.stage.run(StageOptions())
    calls = len(harness.checkout.calls)

    summary = harness.new_stage().run(StageOptions())

    assert summary.completed == ()
    assert len(harness.checkout.calls) == calls


def test_force_checks_every_starter_again() -> None:
    harness = _Harness([_row("a", _STARTER)])
    harness.stage.run(StageOptions())

    summary = harness.stage.run(StageOptions(force=True))

    assert summary.completed == (_repo("a").value,)
    assert len(harness.checkout.calls) == 2


def test_roster_is_rewritten_after_each_unit() -> None:
    harness = _Harness([_row("a", _STARTER), _row("b", _STARTER), _row("r", _RESERVE)])

    harness.stage.run(StageOptions())

    assert harness.roster.overwrites == 2


def test_unit_with_bad_data_fails_alone_and_the_loop_ends() -> None:
    harness = _Harness([_row("a", _STARTER), _row("b", _STARTER)], released=["b"])

    summary = harness.stage.run(StageOptions())

    rows = harness.by_name()
    assert summary.failed == (_repo("a").value,)
    assert rows["a"].module_count is None
    assert rows["b"].module_count == len(MODULES)
    assert harness.logger.failures[0][0] == _repo("a").value
    assert "run revarq-collect-releases first" in harness.logger.failures[0][1]


def test_only_limits_the_starters_checked() -> None:
    harness = _Harness([_row("a", _STARTER), _row("b", _STARTER)])

    summary = harness.stage.run(StageOptions(only=frozenset({_repo("b")})))

    assert summary.completed == (_repo("b").value,)
    assert harness.by_name()["a"].module_count is None


def test_stage_name_is_the_progress_key() -> None:
    harness = _Harness([_row("a", _STARTER)])

    harness.stage.run(StageOptions())

    assert STAGE == "check-repository"
    assert harness.progress.status_of(STAGE, _repo("a").value) is ProgressStatus.OK


def test_roster_not_progress_is_the_resume_key() -> None:
    harness = _Harness([_row("a", _STARTER)])
    harness.progress.mark(STAGE, _repo("a").value, ProgressStatus.OK)

    summary = harness.stage.run(StageOptions())

    assert summary.completed == (_repo("a").value,)
    assert harness.by_name()["a"].module_count == len(MODULES)


def test_promoted_reserve_is_checked_even_when_not_selected_by_only() -> None:
    rows = [_row("a", _STARTER), _row("b", _STARTER), _row("r", _RESERVE)]
    harness = _Harness(rows, thin_layouts=("a",))

    summary = harness.stage.run(StageOptions(only=frozenset({_repo("a")})))

    result = harness.by_name()
    assert summary.completed == (_repo("a").value, _repo("r").value)
    assert result["r"].module_count == len(MODULES)
    assert result["b"].module_count is None


def test_checkout_failure_counts_as_c12_and_promotes() -> None:
    rows = [_row("a", _STARTER), _row("r", _RESERVE)]
    harness = _Harness(rows, unknown_commits=("a",))

    harness.stage.run(StageOptions())

    result = harness.by_name()
    assert result["a"].status is RepositoryStatus.EXTRACTOR_FAILURE
    assert result["a"].failed_criteria == ("C12",)
    assert result["r"].status is _STARTER
    assert "unknown commit" in harness.logger.failures[0][1]


def test_missing_releases_fail_the_unit_without_promotion() -> None:
    rows = [_row("a", _STARTER), _row("r", _RESERVE)]
    harness = _Harness(rows, released=["r"])

    summary = harness.stage.run(StageOptions())

    result = harness.by_name()
    assert summary.failed == (_repo("a").value,)
    assert result["a"].status is _STARTER
    assert result["r"].status is _RESERVE
    assert harness.logger.failures[0][1].startswith("run revarq-collect-releases first:")
