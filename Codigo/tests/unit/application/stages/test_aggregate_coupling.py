from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.snapshot_source import SnapshotSource
from revarq.application.stage_options import StageOptions
from revarq.application.stages.aggregate_coupling import AggregateCoupling, CouplingInputs
from revarq.application.stages.extract_edges import ExtractEdges
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import MODULES, Scenario
from tests.unit.application.stages.edge_stage_inputs import (
    release_lookup,
    release_records,
    roster_of,
)

_TOOL = "grimp 3.9"


class _Harness:
    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self.releases: ReleaseLookup = release_lookup(scenario)
        self.unchecked: tuple[str, ...] = ()
        self.edges: InMemoryRecords[EdgeRecord] = InMemoryRecords(self._edge_records())
        self.coupling: InMemoryRecords[CouplingRecord] = InMemoryRecords()
        self.logger = FakeRunLogger()
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        for release in release_records(scenario):
            self.mark_extracted(release.commit_sha)

    def mark_extracted(self, sha: Sha) -> None:
        unit = f"{self.scenario.repo_id}@{sha}"
        self.progress.mark(ExtractEdges.STAGE, unit, ProgressStatus.OK)

    def _edge_records(self) -> list[EdgeRecord]:
        return [
            EdgeRecord(self.scenario.repo_id, release.commit_sha, edge.source, edge.target, _TOOL)
            for release in release_records(self.scenario)
            for edge in self.scenario.edges_by_sha[release.commit_sha]
        ]

    def stage(self) -> AggregateCoupling:
        scenario = self.scenario
        inputs = CouplingInputs(roster_of(scenario, self.unchecked), self.releases, self.edges)
        source = SnapshotSource(scenario.checkout, lambda _language: scenario.detector)
        return AggregateCoupling(
            inputs, self.coupling, source, progress=self.progress, logger=self.logger
        )

    def by_module(self, index: int) -> dict[str, CouplingRecord]:
        return {
            record.module: record
            for record in self.coupling.read_all()
            if record.release_index == ReleaseIndex(index)
        }


def test_runs_one_unit_per_release() -> None:
    harness = _Harness(Scenario())

    summary = harness.stage().run(StageOptions())

    assert summary.completed == tuple(f"acme__widgets@R{n}" for n in range(6))
    assert not summary.failed


def test_computes_ca_ce_and_instability_per_module() -> None:
    harness = _Harness(Scenario())

    harness.stage().run(StageOptions())

    found = {m: (r.afferent, r.efferent, r.instability) for m, r in harness.by_module(0).items()}
    assert found == {
        "api": (1, 2, 2 / 3),
        "cli": (0, 2, 1.0),
        "core": (2, 0, 0.0),
        "db": (0, 1, 1.0),
        "utils": (2, 0, 0.0),
    }


def test_records_carry_release_sha_and_extractor() -> None:
    harness = _Harness(Scenario())

    harness.stage().run(StageOptions())

    release = release_records(harness.scenario)[2]
    for record in harness.by_module(2).values():
        assert record.commit_sha == release.commit_sha
        assert record.extractor == _TOOL
        assert record.repo_id == harness.scenario.repo_id


def test_an_isolated_module_has_no_instability() -> None:
    harness = _Harness(Scenario())
    harness.edges.overwrite(
        record for record in harness.edges.read_all() if "db" not in record.source_file
    )

    harness.stage().run(StageOptions())

    isolated = harness.by_module(0)["db"]
    assert (isolated.afferent, isolated.efferent, isolated.instability) == (0, 0, None)


def test_a_commit_extracted_with_zero_edges_gets_zero_coupling_for_every_module() -> None:
    harness = _Harness(Scenario())
    empty = release_records(harness.scenario)[3].commit_sha
    harness.edges.overwrite(r for r in harness.edges.read_all() if r.commit_sha != empty)

    summary = harness.stage().run(StageOptions())

    assert not summary.failed
    found = harness.by_module(3)
    assert set(found) == set(MODULES)
    assert {(r.afferent, r.efferent, r.instability) for r in found.values()} == {(0, 0, None)}
    assert {r.extractor for r in found.values()} == {_TOOL}


def test_a_commit_not_extracted_fails_its_unit_and_is_retried_next_run() -> None:
    harness = _Harness(Scenario())
    pending = release_records(harness.scenario)[3].commit_sha
    harness.progress.mark(
        ExtractEdges.STAGE, f"{harness.scenario.repo_id}@{pending}", ProgressStatus.FAILURE
    )

    first = harness.stage().run(StageOptions())

    assert first.failed == ("acme__widgets@R3",)
    assert len(first.completed) == 5
    assert harness.by_module(3) == {}
    reason = harness.logger.failures[0][1]
    assert reason.startswith("edges not extracted for acme__widgets@R3")
    assert "run revarq-extract-edges" in reason

    harness.mark_extracted(pending)
    second = harness.stage().run(StageOptions())

    assert second.completed == ("acme__widgets@R3",)
    assert len(second.skipped) == 5


def test_a_repository_without_any_edge_row_fails_for_lack_of_an_extractor_name() -> None:
    harness = _Harness(Scenario())
    harness.edges.overwrite([])

    summary = harness.stage().run(StageOptions())

    assert len(summary.failed) == 6
    assert harness.coupling.read_all() == []
    assert "no extractor name" in harness.logger.failures[0][1]


def test_rerun_with_force_replaces_the_records_without_duplicating() -> None:
    harness = _Harness(Scenario())
    harness.stage().run(StageOptions())
    first = sorted(harness.coupling.read_all(), key=repr)

    harness.stage().run(StageOptions(force=True))

    assert sorted(harness.coupling.read_all(), key=repr) == first
    assert len(first) == 6 * len(MODULES)


def test_a_repository_without_releases_fails_its_own_unit() -> None:
    harness = _Harness(Scenario())
    harness.releases = ReleaseLookup([])

    summary = harness.stage().run(StageOptions())

    assert summary.failed == ("acme__widgets@unlisted",)
    assert "releases_Pn.csv" in harness.logger.failures[0][1]


def test_only_selects_repositories() -> None:
    harness = _Harness(Scenario())

    summary = harness.stage().run(StageOptions(only=frozenset({RepoId("other", "repo")})))

    assert summary.completed == ()
    assert harness.coupling.read_all() == []


def test_an_unchecked_starter_is_skipped_and_logged_while_checked_ones_run() -> None:
    harness = _Harness(Scenario())
    harness.unchecked = ("z/unchecked",)

    summary = harness.stage().run(StageOptions())

    assert summary.completed == tuple(f"acme__widgets@R{n}" for n in range(6))
    assert not summary.failed
    assert harness.logger.infos == [
        "z__unchecked: skipped, not checked yet (run revarq-check-repo)"
    ]
