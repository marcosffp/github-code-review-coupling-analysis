import re
from collections.abc import Collection
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.github.http.thread_activity import ThreadActivity
from revarq.adapters.storage.schemas.candidates_decision import (
    CANDIDATE_DECISION_SCHEMA,
    CANDIDATE_EVALUATION_SCHEMA,
    RAW_EVIDENCE_SCHEMA,
)
from revarq.adapters.storage.schemas.funnel_event import FUNNEL_EVENT_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.application.funnel_v13.walk import FunnelWalk
from revarq.application.selection.structure_probe import StructureProbe
from revarq.application.stage_options import StageOptions
from revarq.application.stages.select_repositories import SelectRepositories
from revarq.config.app_config import AppConfig
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError, FailFastAbort, PermanentError
from revarq.domain.funnel.states import Decision, Rq
from revarq.domain.models.candidate_list_entry import CandidateQuery
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.sha import Sha
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.factories.container import Container, ContainerOverrides
from tests.fakes.app_config_builders import EXAMPLE_CONFIG
from tests.fakes.builders import pull_request
from tests.fakes.fake_clock import FakeClock
from tests.fakes.scenario import Scenario
from tests.fakes.structure_builders import structure_measures


def passing_metadata(repo_id: RepoId) -> RepositoryMetadata:
    return RepositoryMetadata(
        repo_id=repo_id,
        primary_language="Python",
        stars=500,
        merged_pr_total=2000,
        last_commit_at=datetime(2026, 9, 1, tzinfo=UTC),
        default_branch="main",
    )


def _config(tmp_path: Path, selection: str = "", run: str = "", study: bool = True) -> AppConfig:
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    text = re.sub(r'^data_dir = "[^"]*"', 'data_dir = "data"', text, flags=re.MULTILINE)
    text = re.sub(r'^adapter = "[^"]*"', 'adapter = "csv"', text, flags=re.MULTILINE)
    text = text.replace('member = "P1"', f'member = "P1"\n{run}', 1)
    text = text.replace("delta_sample_size = 3", f"delta_sample_size = 3\n{selection}", 1)
    if study:
        text += '\n[study]\nwindow_end = "2024-12-31"\nwindow_count = 4\n'
    path = tmp_path / "revarq.toml"
    path.write_text(text, encoding="utf-8")
    return load_config(path)


class _Search:
    def __init__(self, count: int) -> None:
        self.queries = 0
        self._count = count

    def candidates(self, language: Language, query: CandidateQuery) -> tuple[RepoId, ...]:
        self.queries += 1
        return tuple(RepoId("acme", f"{language.value[:2]}-{n:02d}") for n in range(self._count))


class _Info:
    def metadata(self, repo: RepoId) -> RepositoryMetadata:
        return passing_metadata(repo)

    def merged_pull_request_count(self, repo: RepoId, since: datetime) -> int:
        return 0


class _Counts:
    def merged_count_between(self, repo: RepoId, start: datetime, end: datetime) -> int:
        return 2000


class _Commits:
    def commit_counts(self, repo: RepoId, start: datetime, end: datetime) -> CommitCounts:
        return CommitCounts(100, 10)


class _PullRequests:
    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        files = (ChangedFile("pkg/a.py", 1, 0),)
        return tuple(pull_request(number=n, files=files) for n in range(1, 31))


class _WindowCommits:
    def last_commit_until(self, repo: RepoId, moment: datetime) -> CommitPoint:
        return CommitPoint(Sha("a" * 40), moment)


class _Assessor:
    """Aprova a estrutura, salvo os repositórios de ``weak``."""

    def __init__(self, weak: frozenset[RepoId] = frozenset()) -> None:
        self.weak = weak

    def assess(self, probe: StructureProbe) -> StructureAssessment:
        if probe.repo in self.weak:
            return StructureAssessment(None, "clone failed")
        return StructureAssessment(structure_measures(probe.language))


def _overrides(search: _Search, assessor: _Assessor | None = None) -> ContainerOverrides:
    pilot = Scenario()
    return ContainerOverrides(
        clock=FakeClock(),
        search=pilot.search,
        releases=pilot.releases,
        candidate_search=search,
        merged_counts=_Counts(),
        commit_activity=_Commits(),
        info=_Info(),
        pull_requests=_PullRequests(),
        window_commits=_WindowCommits(),
        structure_assessor=assessor or _Assessor(),
    )


def test_a_configured_study_selects_the_protocol_walk(tmp_path: Path) -> None:
    with Container(_config(tmp_path), {}, _overrides(_Search(1))) as container:
        assert isinstance(container.select_repositories(), FunnelWalk)


def test_without_a_study_the_pilot_draw_stays_the_default(tmp_path: Path) -> None:
    with Container(_config(tmp_path, study=False), {}, _overrides(_Search(1))) as container:
        assert isinstance(container.select_repositories(), SelectRepositories)


def test_the_pilot_mode_can_be_pinned_even_with_a_study(tmp_path: Path) -> None:
    config = _config(tmp_path, selection='mode = "pilot"')
    with Container(config, {}, _overrides(_Search(1))) as container:
        assert isinstance(container.select_repositories(), SelectRepositories)


def test_the_protocol_mode_needs_the_study_window_end(tmp_path: Path) -> None:
    config = _config(tmp_path, selection='mode = "protocol"', study=False)
    with (
        Container(config, {}, _overrides(_Search(1))) as container,
        pytest.raises(ConfigurationError, match=r"study\.window_end is required"),
    ):
        container.select_repositories()


def test_the_walk_selects_a_roster_for_the_configured_members(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 4", run='members = ["P1", "ana", "bia"]')
    search = _Search(6)

    with Container(config, {}, _overrides(search)) as container:
        summary = container.select_repositories().run(StageOptions())
        stored = {
            member: container.storage.reader(REPOS_SCHEMA, member.value).read_all()
            for member in config.run.members
        }
        decisions = container.storage.reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all()

    assert not summary.has_failures
    assert config.run.members == (Member.P1, Member("ana"), Member("bia"))
    assert sorted(len(records) for records in stored.values()) == [1, 1, 2]
    assert len(decisions) == 4
    assert {d.rq1 for d in decisions} == {Decision.ELEGIVEL}
    assert search.queries == 2  # uma consulta por linguagem


def test_the_walk_stops_when_the_list_ends_before_the_target(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 50")

    with Container(config, {}, _overrides(_Search(3))) as container:
        summary = container.select_repositories().run(StageOptions())
        stored = [
            record
            for member in config.run.members
            for record in container.storage.reader(REPOS_SCHEMA, member.value).read_all()
        ]

    assert not summary.has_failures
    assert len(stored) == 6  # a lista esgotou: não é erro, só menos aprovados


def test_the_used_repositories_are_dropped_from_the_list(tmp_path: Path) -> None:
    used = tmp_path / "old.csv"
    used.write_text("repo_id\nacme__py-00\nacme__ty-00\n", encoding="utf-8")
    config = _config(tmp_path, 'target_approved = 50\nexcluded_repos_file = "old.csv"')
    assert config.selection.excluded_repos_file == used.resolve()

    with Container(config, {}, _overrides(_Search(3))) as container:
        container.select_repositories().run(StageOptions())
        decisions = container.storage.reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all()

    assert len(decisions) == 4  # restam 2 por linguagem
    assert all(
        d.repo_id not in {RepoId("acme", "py-00"), RepoId("acme", "ty-00")} for d in decisions
    )


def test_a_weak_structure_keeps_rq1_but_rejects_the_structural_rqs(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 2")
    weak = frozenset({RepoId("acme", f"{p}-{n:02d}") for p in ("py", "ty") for n in range(6)})

    with Container(config, {}, _overrides(_Search(6), _Assessor(weak))) as container:
        container.select_repositories().run(StageOptions())
        decisions = container.storage.reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all()
        evaluations = container.storage.reader(CANDIDATE_EVALUATION_SCHEMA, "P1").read_all()

    assert {d.rq1 for d in decisions} == {Decision.ELEGIVEL}  # RQ1 não exige estrutura
    assert {d.rq3 for d in decisions} == {Decision.NAO_DETERMINADO}  # extração falhou: FALHA
    assert {d.attempts for d in decisions} == {2}  # reavaliados no passe final
    assert {e.criterion for e in evaluations if e.rq is Rq.RQ3} >= {"S2", "S1"}


def test_the_walk_writes_one_event_per_stage_and_the_monitoring_report(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 2")

    with Container(config, {}, _overrides(_Search(6))) as container:
        container.select_repositories().run(StageOptions())
        events = container.storage.reader(FUNNEL_EVENT_SCHEMA, "P1").read_all()
        report = container.monitoring_report(hours_left=100.0)

    stages = {event.stage for event in events}
    assert stages == {"universe", "t6", "harvest", "structure"}
    assert {event.result for event in events} == {"PASSA"}
    assert {event.run_id for event in events} == {container.run_id}
    assert {event.round for event in events} == {1}
    assert len(events) == 2 * 4  # dois aprovados, quatro etapas cada
    assert report.approved == 2
    assert report.target == 2
    assert report.discovered == 12
    assert "2/2 approved" in report.render()


class _BrokenPullRequests:
    """Reproduz a v2: toda consulta de PRs falha com o mesmo defeito de GraphQL."""

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        raise PermanentError(f"{repo.value}: Expected NAME, actual: RCURLY at {len(repo.value)}")


def _run_walk(container: Container) -> None:
    container.select_repositories().run(StageOptions())


def test_the_same_defect_in_every_unit_aborts_the_walk_instead_of_burning_the_list(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path, "target_approved = 30")  # o lote tem mais de 5 unidades
    overrides = replace(_overrides(_Search(30)), pull_requests=_BrokenPullRequests())

    with (
        Container(config, {}, overrides) as container,
        pytest.raises(FailFastAbort, match="same error"),
    ):
        _run_walk(container)


class _Discarding:
    """Descarta 10 PRs de cada 40, como uma fonte que registrou anomalias com ``failure``."""

    def __init__(self) -> None:
        self.activity: ThreadActivity | None = None

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        assert self.activity is not None
        for _ in range(10):
            self.activity.count_discard()
        return _PullRequests().merged_between(repo, base_branch, start, end)


def test_more_than_five_percent_of_pull_requests_discarded_fails_the_unit(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 2")
    discarding = _Discarding()
    overrides = replace(_overrides(_Search(6)), pull_requests=discarding)

    with Container(config, {}, overrides) as container:
        discarding.activity = container.activity
        summary = container.select_repositories().run(StageOptions())

    assert summary.has_failures
    assert not any("approved" in unit for unit in summary.completed)


def test_every_row_the_walk_writes_carries_the_run_stamp(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 2")

    with Container(config, {}, _overrides(_Search(6))) as container:
        container.select_repositories().run(StageOptions())
        stamp = container.stamp
        rows: list[Any] = [
            *container.storage.reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all(),
            *container.storage.reader(CANDIDATE_EVALUATION_SCHEMA, "P1").read_all(),
            *container.storage.reader(RAW_EVIDENCE_SCHEMA, "P1").read_all(),
            *container.storage.reader(FUNNEL_EVENT_SCHEMA, "P1").read_all(),
        ]

    assert rows
    assert {row.execution_id for row in rows} == {stamp.execution_id}
    assert {row.config_hash for row in rows} == {config.config_hash}
    assert {row.commit_revarq for row in rows} == {stamp.commit_revarq}
    assert stamp.execution_id != "desconhecida"
    assert len(config.config_hash) == 64


def test_the_execution_id_survives_a_restart(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 2")

    with Container(config, {}, _overrides(_Search(6))) as first:
        first_id = first.stamp.execution_id
        first_run = first.run_id
    with Container(config, {}, _overrides(_Search(6))) as second:
        assert second.stamp.execution_id == first_id  # a mesma coleta
        assert second.run_id != first_run  # outro processo
