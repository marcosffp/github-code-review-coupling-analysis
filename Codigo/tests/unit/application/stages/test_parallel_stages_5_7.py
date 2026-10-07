"""Etapas 5 a 7 com ``jobs`` > 1: mesma saída da execução em série, um grupo por repositório."""

import threading
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import pytest

from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.snapshot_source import SnapshotSource
from revarq.application.stage_options import StageOptions
from revarq.application.stages.aggregate_coupling import AggregateCoupling, CouplingInputs
from revarq.application.stages.compute_delta import ComputeDelta, DeltaInputs
from revarq.application.stages.extract_edges import EdgeInputs, ExtractEdges
from revarq.application.unit_of_work import RunSummary
from revarq.domain.errors import PermanentError
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.ports.dependency_extractor import DependencyExtractor
from tests.fakes.contract_builders import pull_request_record, repository
from tests.fakes.fake_local_code import FakeCheckout, FakeExtractor, FakeLayoutDetector
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import MODULES, Scenario
from tests.fakes.synchronized_ports import (
    SharedPorts,
    synchronized_reader,
    synchronized_writer,
)

_SCENARIO = Scenario()
_NAMES = ("a", "b", "c", "d")
_PR_NUMBERS = (1, 2)
_BARRIER_TIMEOUT = 5.0
_WIDEN_WINDOW = 0.002


def _repo(name: str) -> RepoId:
    return RepoId("acme", name)


def _root(repo: RepoId, sha: Sha) -> Path:
    return Path(f"/fake/{repo}/{sha}")


class _BatchingRecords[R](InMemoryRecords[R]):
    """Escritor que também sabe trocar vários grupos de uma vez (o caminho em lote)."""

    def replace_matching_many(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        self.replace_matching(predicate, records)


class _MeetingExtractor:
    """Na primeira extração de cada repositório, espera os outros chegarem."""

    def __init__(self, inner: FakeExtractor, parties: int) -> None:
        self._inner = inner
        self._barrier = threading.Barrier(parties, timeout=_BARRIER_TIMEOUT)
        self._met: set[str] = set()
        self._lock = threading.Lock()

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        repo = root.parts[2]
        with self._lock:
            first = repo not in self._met
            self._met.add(repo)
        if first:
            self._barrier.wait()
        return self._inner.extract(root, files)


class _ExclusiveExtractor:
    """Anota o maior número de extrações ao mesmo tempo dentro de um mesmo repositório."""

    def __init__(self, inner: FakeExtractor) -> None:
        self._inner = inner
        self._lock = threading.Lock()
        self._active: Counter[str] = Counter()
        self.peak: Counter[str] = Counter()

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        repo = root.parts[2]
        with self._lock:
            self._active[repo] += 1
            self.peak[repo] = max(self.peak[repo], self._active[repo])
        try:
            threading.Event().wait(_WIDEN_WINDOW)  # só alarga a janela onde um erro apareceria
            return self._inner.extract(root, files)
        finally:
            with self._lock:
                self._active[repo] -= 1


class _ExclusiveCheckout(FakeCheckout):
    """Anota o maior número de checkouts ao mesmo tempo dentro de um mesmo repositório."""

    def __init__(self, files: dict[tuple[RepoId, Sha], tuple[str, ...]]) -> None:
        super().__init__(files)
        self._guard = threading.Lock()
        self._active: Counter[str] = Counter()
        self.peak: Counter[str] = Counter()

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        with self._guard:
            self._active[repo.value] += 1
            self.peak[repo.value] = max(self.peak[repo.value], self._active[repo.value])
        try:
            threading.Event().wait(_WIDEN_WINDOW)
            return super().checkout(repo, sha)
        finally:
            with self._guard:
                self._active[repo.value] -= 1


@dataclass(frozen=True, slots=True)
class _Outcome:
    summaries: tuple[RunSummary, ...]
    edges: list[EdgeRecord]
    couplings: list[CouplingRecord]
    deltas: list[DeltaRecord]
    progress: list[tuple[str, str, str, str | None]]
    failures: list[tuple[str, str]]


class _World:
    """Vários repositórios com a história do ``Scenario``; ``broken`` perde uma extração."""

    def __init__(
        self,
        names: tuple[str, ...] = _NAMES,
        *,
        batching: bool = True,
        broken: tuple[str, ...] = (),
        wrap_extractor: Callable[[FakeExtractor], DependencyExtractor] | None = None,
        checkout: FakeCheckout | None = None,
    ) -> None:
        self.repos = [_repo(name) for name in names]
        selector = ReleaseSelector(StableTagPolicy(), 6)
        self.roster = RepositoryRoster(
            [repository(repo.full_name, module_count=len(MODULES)) for repo in self.repos]
        )
        self.releases = ReleaseLookup(self._releases(selector))
        self.pull_requests: list[PullRequestRecord] = self._pull_requests()
        self.shared = SharedPorts()
        self.edges: InMemoryRecords[EdgeRecord] = self._records(batching)
        self.couplings: InMemoryRecords[CouplingRecord] = self._records(batching)
        self.deltas: InMemoryRecords[DeltaRecord] = self._records(batching)
        self.checkout = checkout or FakeCheckout(self.files())
        detector = FakeLayoutDetector(
            {_root(r, sha): _SCENARIO.layout for r in self.repos for sha in _SCENARIO.edges_by_sha}
        )
        failures = {
            _root(_repo(name), self.pull_requests[0].parent_sha): PermanentError("extractor died")
            for name in broken
        }
        extractor = FakeExtractor(
            {
                _root(r, sha): found
                for r in self.repos
                for sha, found in _SCENARIO.edges_by_sha.items()
            },
            failures=failures,
        )
        self.extractor: DependencyExtractor = (
            wrap_extractor(extractor) if wrap_extractor else extractor
        )
        self.source = SnapshotSource(self.checkout, lambda _language: detector)

    def _records[R](self, batching: bool) -> InMemoryRecords[R]:
        return _BatchingRecords() if batching else InMemoryRecords()

    def _releases(self, selector: ReleaseSelector) -> list[ReleaseRecord]:
        return [r for repo in self.repos for r in selector.select(repo, _SCENARIO.tags)]

    def _pull_requests(self) -> list[PullRequestRecord]:
        by_number = {pr.number: pr for pr in _SCENARIO.pull_requests}
        return [
            pull_request_record(
                number,
                repo.full_name,
                parent_sha=by_number[number].parent_sha,
                merge_commit_sha=by_number[number].merge_commit_sha,
                touched_modules=("core",),
                touched_module_count=1,
                in_delta_sample=True,
            )
            for repo in self.repos
            for number in _PR_NUMBERS
        ]

    def files(self) -> dict[tuple[RepoId, Sha], tuple[str, ...]]:
        probe = _SCENARIO.checkout
        files = {
            sha: probe.tracked_files(probe.checkout(_SCENARIO.repo_id, sha))
            for sha in _SCENARIO.edges_by_sha
        }
        return {(repo, sha): found for repo in self.repos for sha, found in files.items()}

    def extract_stage(self) -> ExtractEdges:
        inputs = EdgeInputs(
            self.roster, self.releases, synchronized_reader(InMemoryRecords(self.pull_requests))
        )
        return ExtractEdges(
            inputs,
            synchronized_writer(self.edges),
            self.source,
            lambda _language: self.extractor,
            progress=self.shared.progress,
            logger=self.shared.logger,
        )

    def coupling_stage(self) -> AggregateCoupling:
        inputs = CouplingInputs(self.roster, self.releases, synchronized_reader(self.edges))
        return AggregateCoupling(
            inputs,
            synchronized_writer(self.couplings),
            self.source,
            progress=self.shared.progress,
            logger=self.shared.logger,
        )

    def delta_stage(self) -> ComputeDelta:
        inputs = DeltaInputs(
            self.roster,
            synchronized_reader(InMemoryRecords(self.pull_requests)),
            synchronized_reader(self.edges),
        )
        return ComputeDelta(
            inputs,
            synchronized_writer(self.deltas),
            self.source,
            progress=self.shared.progress,
            logger=self.shared.logger,
        )

    def run_all(self, jobs: int) -> _Outcome:
        options = StageOptions(jobs=jobs)
        summaries = (
            self.extract_stage().run(options),
            self.coupling_stage().run(options),
            self.delta_stage().run(options),
        )
        return _Outcome(
            summaries,
            sorted(self.edges.read_all(), key=repr),
            sorted(self.couplings.read_all(), key=repr),
            sorted(self.deltas.read_all(), key=repr),
            self.shared.progress_snapshot(),
            self.shared.failure_snapshot(),
        )


@pytest.mark.parametrize("batching", [True, False], ids=["batched", "per-unit"])
def test_stages_5_to_7_with_four_jobs_match_the_serial_run(batching: bool) -> None:
    serial = _World(batching=batching, broken=("c",)).run_all(1)
    parallel = _World(batching=batching, broken=("c",)).run_all(4)

    assert parallel == serial
    extracted, coupled, computed = serial.summaries
    assert extracted.failed
    assert extracted.completed
    assert coupled.completed
    assert computed.completed
    assert serial.edges
    assert serial.couplings
    assert serial.deltas


@pytest.mark.parametrize("batching", [True, False], ids=["batched", "per-unit"])
def test_a_failing_unit_in_one_repository_does_not_touch_the_others(batching: bool) -> None:
    world = _World(batching=batching, broken=("c",))

    summary = world.extract_stage().run(StageOptions(jobs=4))

    assert {unit.split("@")[0] for unit in summary.failed} == {_repo("c").value}
    done = {unit.split("@")[0] for unit in summary.completed}
    assert {_repo(name).value for name in ("a", "b", "d")} <= done


@pytest.mark.parametrize("batching", [True, False], ids=["batched", "per-unit"])
def test_stage_5_extracts_three_repositories_at_the_same_time(batching: bool) -> None:
    names = _NAMES[:3]
    world = _World(
        names, batching=batching, wrap_extractor=lambda inner: _MeetingExtractor(inner, 3)
    )

    summary = world.extract_stage().run(StageOptions(jobs=3))

    assert not summary.failed
    assert summary.completed


@pytest.mark.parametrize("batching", [True, False], ids=["batched", "per-unit"])
def test_one_repository_never_has_two_checkouts_or_extractions_at_once(batching: bool) -> None:
    files = _World(_NAMES, batching=batching).files()
    checkout = _ExclusiveCheckout(files)
    holder: list[_ExclusiveExtractor] = []

    def wrap(inner: FakeExtractor) -> DependencyExtractor:
        holder.append(_ExclusiveExtractor(inner))
        return holder[0]

    world = _World(_NAMES, batching=batching, wrap_extractor=wrap, checkout=checkout)

    summary = world.extract_stage().run(StageOptions(jobs=4))

    assert summary.completed
    assert max(holder[0].peak.values()) == 1
    assert max(checkout.peak.values()) == 1
    assert len(holder[0].peak) == len(_NAMES)
