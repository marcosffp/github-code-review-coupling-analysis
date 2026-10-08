"""Etapas 3 e 4 com ``jobs`` > 1: mesma saída da execução em série, sem perder atualização."""

import contextlib
import threading
from collections.abc import Collection
from datetime import datetime
from pathlib import Path

import pytest

from revarq.application.release_lookup import ReleaseLookup
from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.stages.check_repository import CheckRepository
from revarq.application.stages.collect_pull_requests import CollectPullRequests
from revarq.application.unit_of_work import RunSummary
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.storage import RecordReader
from tests.fakes.fake_github import FakePullRequestSource, FakeRepositoryInfo
from tests.fakes.fake_local_code import FakeCheckout, FakeExtractor, FakeLayoutDetector
from tests.fakes.in_memory_pull_request_store import InMemoryPullRequestStore
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.scenario import Scenario
from tests.fakes.synchronized_ports import (
    SharedPorts,
    synchronized_reader,
    synchronized_writer,
)

_SCENARIO = Scenario()
_SHA = _SCENARIO.tags[-1].commit_sha  # R5
_BARRIER_TIMEOUT = 5.0
_STARTERS = ("s0", "s1", "s2", "s3", "s4", "s5")
_RESERVES = ("r0", "r1", "r2", "r3")
_FIRST_RESERVE_POSITION = 21


def _repo(name: str) -> RepoId:
    return RepoId("acme", name)


def _root(name: str, sha: object = _SHA) -> Path:
    return Path(f"/fake/{_repo(name)}/{sha}")


def _roster_rows() -> list[RepositoryRecord]:
    starters = [
        RepositoryRecord(
            _repo(name), Member.P1, Language.PYTHON, RepositoryStatus.STARTER, draw_position=index
        )
        for index, name in enumerate(_STARTERS, 1)
    ]
    reserves = [
        RepositoryRecord(
            _repo(name),
            Member.P1,
            Language.PYTHON,
            RepositoryStatus.RESERVE,
            draw_position=_FIRST_RESERVE_POSITION + index,
        )
        for index, name in enumerate(_RESERVES)
    ]
    return [*starters, *reserves]


class _Rendezvous:
    """Dois repositórios chegam juntos ao detector; só então as leituras do roster se encontram.

    Sem uma trava em volta de "ler, aplicar, regravar", as duas threads leriam o mesmo roster
    antigo e uma promoção se perderia. Com a trava, o encontro nunca se completa (a segunda
    thread espera a primeira) e a barreira estoura sem prejuízo.
    """

    def __init__(self, parties: int) -> None:
        self.detect = threading.Barrier(parties, timeout=_BARRIER_TIMEOUT)
        self.reads = threading.Barrier(parties, timeout=0.3)
        self.armed = threading.Event()


class _MeetingDetector(FakeLayoutDetector):
    def __init__(self, layouts: dict[Path, ModuleLayout], rendezvous: _Rendezvous) -> None:
        super().__init__(layouts)
        self._rendezvous = rendezvous

    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        layout = super().detect(root, files)
        self._rendezvous.detect.wait()
        self._rendezvous.armed.set()
        return layout


class _MeetingReader:
    def __init__(self, inner: RecordReader[RepositoryRecord], rendezvous: _Rendezvous) -> None:
        self._inner = inner
        self._rendezvous = rendezvous

    def read_all(self) -> list[RepositoryRecord]:
        records = self._inner.read_all()
        if self._rendezvous.armed.is_set():
            with contextlib.suppress(threading.BrokenBarrierError):
                self._rendezvous.reads.wait()
        return records


class _Check:
    """A etapa 3 com roster de seis titulares e quatro reservas, uns com poucos módulos."""

    def __init__(self, thin: tuple[str, ...], rendezvous: _Rendezvous | None = None) -> None:
        names = [*_STARTERS, *_RESERVES]
        self.roster: InMemoryRecords[RepositoryRecord] = InMemoryRecords(_roster_rows())
        releases = [
            release
            for name in names
            for release in ReleaseSelector(StableTagPolicy(), 6).select(_repo(name), _SCENARIO.tags)
        ]
        files = _SCENARIO.checkout.tracked_files(
            _SCENARIO.checkout.checkout(_SCENARIO.repo_id, _SHA)
        )
        layouts = {_root(name): _layout(name in thin) for name in names}
        detector = (
            FakeLayoutDetector(layouts)
            if rendezvous is None
            else _MeetingDetector(layouts, rendezvous)
        )
        reader: RecordReader[RepositoryRecord] = synchronized_reader(self.roster)
        if rendezvous is not None:
            reader = _MeetingReader(reader, rendezvous)
        self.shared = SharedPorts()
        edges = {_root(name): _SCENARIO.edges_by_sha[_SHA] for name in names}
        extractor = FakeExtractor(edges)
        self.stage = CheckRepository(
            roster_reader=reader,
            roster_writer=synchronized_writer(self.roster),
            release_reader=synchronized_reader(InMemoryRecords(releases)),
            checkout=FakeCheckout({(_repo(name), _SHA): files for name in names}),
            detector_for=lambda _language: detector,
            extractor_for=lambda _language: extractor,
            classifier_for=production_files_for,
            thresholds=AcceptanceThresholds(),
            member=Member.P1,
            logger=self.shared.logger,
            progress=self.shared.progress,
        )

    def rows(self) -> dict[str, RepositoryRecord]:
        return {row.repo_id.name: row for row in self.roster.read_all()}

    def statuses(self) -> dict[str, str]:
        return {name: row.status.name.lower() for name, row in self.rows().items()}


def _layout(thin: bool) -> ModuleLayout:
    roots = _SCENARIO.layout.roots
    return ModuleLayout(dict(list(roots.items())[:2]) if thin else roots)


def _check(jobs: int, thin: tuple[str, ...]) -> tuple[RunSummary, _Check]:
    check = _Check(thin)
    return check.stage.run(StageOptions(jobs=jobs)), check


def test_stage_3_with_four_jobs_matches_the_serial_run() -> None:
    thin = ("s1", "s3", "r0")

    serial_summary, serial = _check(1, thin)
    parallel_summary, parallel = _check(4, thin)

    assert sorted(parallel_summary.completed) == sorted(serial_summary.completed)
    assert parallel_summary.failed == serial_summary.failed
    assert parallel.roster.read_all() == serial.roster.read_all()
    assert parallel.shared.progress_snapshot() == serial.shared.progress_snapshot()
    assert parallel.shared.failure_snapshot() == serial.shared.failure_snapshot()


def test_stage_3_promotes_reserves_in_draw_order_across_passes() -> None:
    _, check = _check(4, ("s1", "s3", "r0"))

    assert check.statuses() == {
        "s0": "starter",
        "s1": "rejected",
        "s2": "starter",
        "s3": "rejected",
        "s4": "starter",
        "s5": "starter",
        "r0": "rejected",  # a primeira reserva foi promovida, mas também reprovou
        "r1": "starter",
        "r2": "starter",
        "r3": "reserve",
    }
    assert all(
        row.module_count is not None
        for row in check.rows().values()
        if row.status is RepositoryStatus.STARTER
    )


def test_stage_3_two_failures_at_once_promote_two_distinct_reserves() -> None:
    rendezvous = _Rendezvous(2)
    check = _Check(("s1", "s3"), rendezvous)

    summary = check.stage.run(StageOptions(only=frozenset({_repo("s1"), _repo("s3")}), jobs=2))

    assert not summary.failed
    assert check.statuses()["r0"] == "starter"
    assert check.statuses()["r1"] == "starter"
    assert check.statuses()["r2"] == "reserve"
    assert check.rows()["s1"].status is RepositoryStatus.REJECTED
    assert check.rows()["s3"].status is RepositoryStatus.REJECTED


class _Collect:
    """A etapa 4 sobre vários titulares, todos com a mesma história que o ``Scenario``."""

    def __init__(self, names: tuple[str, ...], meeting: threading.Barrier | None = None) -> None:
        repos = [_repo(name) for name in names]
        self.names = names
        selector = ReleaseSelector(StableTagPolicy(), 6)
        releases: list[ReleaseRecord] = [
            release for repo in repos for release in selector.select(repo, _SCENARIO.tags)
        ]
        roster = RepositoryRoster(
            [
                RepositoryRecord(
                    repo, Member.P2, Language.PYTHON, RepositoryStatus.STARTER, module_count=5
                )
                for repo in repos
            ]
        )
        self.records = InMemoryPullRequestStore()
        self.shared = SharedPorts()
        probe = _SCENARIO.checkout
        files = {
            (repo, sha): probe.tracked_files(probe.checkout(_SCENARIO.repo_id, sha))
            for repo in repos
            for sha in _SCENARIO.edges_by_sha
        }
        layouts = {
            Path(f"/fake/{repo}/{sha}"): _SCENARIO.layout
            for repo in repos
            for sha in _SCENARIO.edges_by_sha
        }
        pr_source = FakePullRequestSource(dict.fromkeys(repos, _SCENARIO.pull_requests))
        self.stage = CollectPullRequests(
            roster=roster,
            releases=ReleaseLookup(releases),
            pr_source=_MeetingPullRequests(pr_source, meeting) if meeting else pr_source,
            info=FakeRepositoryInfo(
                dict.fromkeys(repos, _SCENARIO.metadata), dict.fromkeys(repos, 200)
            ),
            checkout=FakeCheckout(files),
            detector=FakeLayoutDetector(layouts),
            bots=BotDetector(),
            type_classifier=PullRequestTypeClassifier(DEFAULT_PR_TYPE_TABLE),
            sampler=SeededSampler(42),
            ai_agents=AiAgentDetector(),
            delta_sample_size=3,
            store=self.records,
            progress=self.shared.progress,
            logger=self.shared.logger,
        )

    def saved(self) -> list[PullRequestRecord]:
        return sorted(
            self.records.read_all(), key=lambda record: (record.repo_id.value, record.pr_id)
        )


class _MeetingPullRequests:
    def __init__(self, inner: PullRequestSource, barrier: threading.Barrier) -> None:
        self._inner = inner
        self._barrier = barrier

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        self._barrier.wait()  # só passa se vários repositórios chegarem juntos
        return self._inner.merged_between(repo, base_branch, start, end, known=known)


_NAMES = ("a", "b", "c", "d", "e", "f")


def test_stage_4_with_four_jobs_matches_the_serial_run() -> None:
    serial, parallel = _Collect(_NAMES), _Collect(_NAMES)

    serial_summary = serial.stage.run(StageOptions(jobs=1))
    parallel_summary = parallel.stage.run(StageOptions(jobs=4))

    assert parallel_summary == serial_summary
    assert len(parallel_summary.completed) == len(_NAMES)
    assert parallel.saved() == serial.saved()
    assert len(parallel.saved()) == 35 * len(
        _NAMES
    )  # o censo: 6 elegíveis por janela, 4 bots e 1 só de testes
    assert parallel.shared.progress_snapshot() == serial.shared.progress_snapshot()


@pytest.mark.parametrize("parties", [2, 3])
def test_stage_4_collects_repositories_at_the_same_time(parties: int) -> None:
    barrier = threading.Barrier(parties, timeout=_BARRIER_TIMEOUT)
    collection = _Collect(_NAMES[:parties], barrier)

    summary = collection.stage.run(StageOptions(jobs=parties))

    assert len(summary.completed) == parties
