from pathlib import Path

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.snapshot_source import SnapshotSource
from revarq.application.stage_options import StageOptions
from revarq.application.stages.extract_edges import EdgeInputs, ExtractEdges
from revarq.domain.errors import PermanentError
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.dependency_extractor import DependencyExtractor
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_local_code import FakeExtractor
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import Scenario
from tests.unit.application.stages.edge_stage_inputs import (
    extractor_for,
    pull_request_records,
    release_lookup,
    release_records,
    root_of,
    roster_of,
)


class _Unresolved:
    """Extrator que acusa 2 imports internos não resolvidos em cada commit."""

    def __init__(self, inner: FakeExtractor) -> None:
        self._inner = inner

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        extraction = self._inner.extract(root, files)
        return Extraction(extraction.tool, extraction.edges, unresolved=2)


class _Harness:
    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self.edges: InMemoryRecords[EdgeRecord] = InMemoryRecords()
        self.logger = FakeRunLogger()
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        self.prs = pull_request_records(scenario, (1, 2))
        self.releases: ReleaseLookup = release_lookup(scenario)
        self.unchecked: tuple[str, ...] = ()

    def stage(self, extractor: DependencyExtractor | None = None) -> ExtractEdges:
        chosen = extractor or extractor_for(self.scenario)
        inputs = EdgeInputs(
            roster_of(self.scenario, self.unchecked), self.releases, InMemoryRecords(self.prs)
        )
        source = SnapshotSource(self.scenario.checkout, lambda _language: self.scenario.detector)
        return ExtractEdges(
            inputs,
            self.edges,
            source,
            lambda _language: chosen,
            progress=self.progress,
            logger=self.logger,
        )

    def expected_shas(self) -> set[Sha]:
        shas = {release.commit_sha for release in release_records(self.scenario)}
        for pr in self.prs:
            shas |= {pr.parent_sha, pr.merge_commit_sha}
        return shas

    def written_shas(self) -> set[Sha]:
        return {record.commit_sha for record in self.edges.read_all()}


def _unit(scenario: Scenario, sha: Sha) -> str:
    return f"{scenario.repo_id}@{sha}"


def test_runs_one_unit_per_distinct_commit() -> None:
    harness = _Harness(Scenario())

    summary = harness.stage().run(StageOptions())

    expected = {_unit(harness.scenario, sha) for sha in harness.expected_shas()}
    assert set(summary.completed) == expected
    assert not summary.failed
    assert harness.written_shas() == harness.expected_shas()


def test_writes_only_the_production_edges_of_each_commit() -> None:
    scenario = Scenario()
    harness = _Harness(scenario)
    merge = harness.prs[0].merge_commit_sha

    harness.stage().run(StageOptions())

    records = [record for record in harness.edges.read_all() if record.commit_sha == merge]
    assert {FileEdge(r.source_file, r.target_file) for r in records} == set(
        scenario.edges_by_sha[merge]
    )
    assert {record.extractor for record in records} == {"fake 1.0"}
    assert all(record.repo_id == scenario.repo_id for record in records)


def test_drops_edges_that_touch_non_production_files() -> None:
    scenario = Scenario()
    harness = _Harness(scenario)
    sha = release_records(scenario)[0].commit_sha
    noisy = (*scenario.edges_by_sha[sha], FileEdge("tests/test_core.py", "widgets/core/main.py"))
    inner = FakeExtractor({root_of(scenario, sha): noisy})

    harness.stage(inner).run(StageOptions(only=frozenset({RepoId("acme", "widgets")})))

    written = [r for r in harness.edges.read_all() if r.commit_sha == sha]
    assert len(written) == len(scenario.edges_by_sha[sha])


def test_an_extraction_failure_only_fails_that_commit() -> None:
    scenario = Scenario()
    harness = _Harness(scenario)
    bad = release_records(scenario)[1].commit_sha
    failures = {root_of(scenario, bad): PermanentError("extractor crashed")}

    summary = harness.stage(extractor_for(scenario, failures)).run(StageOptions())

    assert summary.failed == (_unit(scenario, bad),)
    assert harness.written_shas() == harness.expected_shas() - {bad}
    assert harness.logger.failures == [(_unit(scenario, bad), "extractor crashed")]


def test_rerun_with_force_replaces_the_edges_without_duplicating() -> None:
    harness = _Harness(Scenario())
    harness.stage().run(StageOptions())
    first = sorted(harness.edges.read_all(), key=repr)

    harness.stage().run(StageOptions(force=True))

    assert sorted(harness.edges.read_all(), key=repr) == first


def test_rerun_skips_completed_units() -> None:
    harness = _Harness(Scenario())
    harness.stage().run(StageOptions())

    summary = harness.stage().run(StageOptions())

    assert summary.completed == ()
    assert len(summary.skipped) == len(harness.expected_shas())


def test_logs_unresolved_imports() -> None:
    harness = _Harness(Scenario())

    harness.stage(_Unresolved(extractor_for(harness.scenario))).run(StageOptions())

    assert harness.logger.infos
    assert all("2 unresolved imports" in message for message in harness.logger.infos)


def test_stays_quiet_without_unresolved_imports() -> None:
    harness = _Harness(Scenario())

    harness.stage().run(StageOptions())

    assert harness.logger.infos == []


def test_only_selects_repositories() -> None:
    harness = _Harness(Scenario())

    summary = harness.stage().run(StageOptions(only=frozenset({RepoId("other", "repo")})))

    assert summary.completed == ()
    assert harness.edges.read_all() == []


def test_a_repository_without_releases_fails_its_own_unit() -> None:
    harness = _Harness(Scenario())
    harness.releases = ReleaseLookup([])

    summary = harness.stage().run(StageOptions())

    assert summary.failed == ("acme__widgets@unlisted",)
    assert "no releases for repository" in harness.logger.failures[0][1]
    assert "releases_Pn.csv" in harness.logger.failures[0][1]


def test_a_commit_without_internal_edges_is_a_completed_unit_with_no_rows() -> None:
    harness = _Harness(Scenario())
    empty = FakeExtractor({root_of(harness.scenario, sha): () for sha in harness.expected_shas()})

    summary = harness.stage(empty).run(StageOptions())

    assert not summary.failed
    assert len(summary.completed) == len(harness.expected_shas())
    assert harness.edges.read_all() == []
    unit = _unit(harness.scenario, release_records(harness.scenario)[0].commit_sha)
    assert harness.progress.status_of(ExtractEdges.STAGE, unit) is ProgressStatus.OK


def test_an_unchecked_starter_is_skipped_and_logged_while_checked_ones_run() -> None:
    harness = _Harness(Scenario())
    harness.unchecked = ("z/unchecked",)

    summary = harness.stage().run(StageOptions())

    assert not summary.failed
    assert harness.written_shas() == harness.expected_shas()
    assert harness.logger.infos == [
        "z__unchecked: skipped, not checked yet (run revarq-check-repo)"
    ]
