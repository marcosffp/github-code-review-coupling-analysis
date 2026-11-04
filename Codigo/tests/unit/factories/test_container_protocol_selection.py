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
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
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
from revarq.domain.rules.hash_partition import hash_slot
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
        created_at=datetime(2020, 1, 1, tzinfo=UTC),  # T7: bem mais de 2 anos em 2026-10-24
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
    def merged_count_between(
        self, repo: RepoId, start: datetime, end: datetime, base_branch: str | None = None
    ) -> int:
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


class _NoPairs:
    """Sem clone: os 14 snapshots têm teste próprio; aqui o A2 passa com pares suficientes, porque
    a meta é a RQ4 e só quem passa o A2 é aprovado."""

    def complete(self, repo: Any, language: Any, measures: Any, pull_requests: Any) -> Any:
        return replace(measures, valid_pairs=5)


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
        pair_completer=_NoPairs(),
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


class _Toolchain:
    def __init__(self, node: str | None) -> None:
        self.node = node

    def node_version(self) -> str | None:
        return self.node

    def git_version(self) -> str | None:
        return "git version 2.45.0"


def test_an_unsupported_node_aborts_the_protocol_walk_before_any_candidate(
    tmp_path: Path,
) -> None:
    search = _Search(1)
    overrides = replace(_overrides(search), toolchain=_Toolchain("v25.6.1"))

    with (
        Container(_config(tmp_path), {}, overrides) as container,
        pytest.raises(ConfigurationError, match=r"25\.6\.1"),
    ):
        container.select_repositories()
    assert search.queries == 0


def test_a_supported_node_lets_the_protocol_walk_start(tmp_path: Path) -> None:
    overrides = replace(_overrides(_Search(1)), toolchain=_Toolchain("v24.1.0"))

    with Container(_config(tmp_path), {}, overrides) as container:
        assert isinstance(container.select_repositories(), FunnelWalk)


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
    # a meta é a RQ4: sem estrutura ninguém é aprovado, a lista esgota (2 candidatos) e o passe
    # final reavalia os dois; as 4 falhas (2 + 2 do passe final) ficam abaixo do fail-fast (5)
    weak = frozenset({RepoId("acme", f"{p}-00") for p in ("py", "ty")})

    with Container(config, {}, _overrides(_Search(1), _Assessor(weak))) as container:
        container.select_repositories().run(StageOptions())
        decisions = container.storage.reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all()
        evaluations = container.storage.reader(CANDIDATE_EVALUATION_SCHEMA, "P1").read_all()

    assert {d.rq1 for d in decisions} == {Decision.ELEGIVEL}  # RQ1 não exige estrutura
    assert {d.rq3 for d in decisions} == {Decision.NAO_DETERMINADO}  # extração falhou: FALHA
    assert {d.attempts for d in decisions} == {2}  # reavaliados no passe final
    assert not any(d.approved for d in decisions)  # sem estrutura não há RQ4, logo ninguém aprova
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
    """Descarta 10 de cada 30 PRs, mas só de um repositório (``bad``)."""

    def __init__(self, bad: str) -> None:
        self.activity: ThreadActivity | None = None
        self._bad = bad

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
        if repo.value == self._bad:
            for _ in range(10):
                self.activity.count_discard()
        return _PullRequests().merged_between(repo, base_branch, start, end)


def test_a_repository_with_too_many_discards_fails_alone_and_does_not_stop_the_walk(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path, "target_approved = 3")
    discarding = _Discarding("acme__py-00")
    overrides = replace(_overrides(_Search(6)), pull_requests=discarding)

    with Container(config, {}, overrides) as container:
        discarding.activity = container.activity
        summary = container.select_repositories().run(StageOptions())
        decisions = {
            d.repo_id.value: d
            for d in container.storage.reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all()
        }

    assert not summary.has_failures
    bad = decisions.get("acme__py-00")
    if bad is not None:  # a ordem por hash decide se ele entrou no prefixo
        assert bad.rq1 is Decision.NAO_DETERMINADO
        assert bad.attempts == 2  # o passe final tentou de novo
        assert bad.persistent_failure
    assert sum(d.approved for d in decisions.values()) == 3


def test_every_unit_discarding_too_much_is_a_systematic_defect_and_aborts(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 30")

    class _AlwaysDiscarding(_Discarding):
        def merged_between(self, repo: RepoId, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
            assert self.activity is not None
            for _ in range(10):
                self.activity.count_discard()
            return _PullRequests().merged_between(repo, *args, **kwargs)  # type: ignore[arg-type]

    discarding = _AlwaysDiscarding("")
    overrides = replace(_overrides(_Search(30)), pull_requests=discarding)

    with Container(config, {}, overrides) as container:
        discarding.activity = container.activity
        with pytest.raises(FailFastAbort):
            container.select_repositories().run(StageOptions())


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


def test_a_stop_before_the_target_leaves_the_resolved_prefix_in_the_roster(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path, "target_approved = 30")
    overrides = replace(_overrides(_Search(6)), pull_requests=_PullRequests())

    with Container(config, {}, overrides) as container:
        container.select_repositories().run(StageOptions())
        stored = [
            record
            for member in config.run.members
            for record in container.storage.reader(REPOS_SCHEMA, member.value).read_all()
        ]

    assert len(stored) == 12  # a lista acabou antes da meta: todos os aprovados ficam


def test_the_walk_archives_every_pull_request_it_harvests(tmp_path: Path) -> None:
    config = _config(tmp_path, "target_approved = 2")

    with Container(config, {}, _overrides(_Search(4))) as container:
        container.select_repositories().run(StageOptions())
        rows = container.storage.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()
        decisions = container.storage.reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all()

    approved = {d.repo_id for d in decisions if d.rq1 is Decision.ELEGIVEL}
    assert len(approved) == 2
    assert {row.repo_id for row in rows} >= approved
    per_repo = {repo: [r for r in rows if r.repo_id == repo] for repo in approved}
    assert all(len(prs) == 30 for prs in per_repo.values())  # os 30 PRs do falso, sem repetição


_PARTITION = (
    'split = "hash"\npartition_salt = "sal-de-teste"\nown_partition = true\ntarget_approved = 8'
)
_MEMBERS = 'members = ["P1", "P2"]'


def test_a_partitioned_walk_evaluates_only_the_slice_of_its_member(tmp_path: Path) -> None:
    config = _config(tmp_path, _PARTITION, run=_MEMBERS)
    search = _Search(20)

    with Container(config, {}, _overrides(search)) as container:
        container.select_repositories().run(StageOptions())
        decisions = container.storage.reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all()

    assert decisions
    assert all(hash_slot("sal-de-teste", d.repo_id.value, 2) == 0 for d in decisions)
    approved = [d for d in decisions if d.rq1 is Decision.ELEGIVEL]
    assert len(approved) == 5  # ceil(8 / 2 x 1,25)


def test_the_two_slices_do_not_overlap_and_positions_are_the_global_ones(tmp_path: Path) -> None:
    seen: dict[str, dict[str, int]] = {}
    for member in ("P1", "P2"):
        (tmp_path / member).mkdir()
        config = _config(tmp_path / member, _PARTITION, run=_MEMBERS)
        config = replace(config, run=replace(config.run, member=Member(member)))
        with Container(config, {}, _overrides(_Search(20))) as container:
            container.select_repositories().run(StageOptions())
            rows = container.storage.reader(CANDIDATE_DECISION_SCHEMA, member).read_all()
        seen[member] = {d.repo_id.value: d.position for d in rows}

    assert seen["P1"]
    assert seen["P2"]
    assert not set(seen["P1"]) & set(seen["P2"])
    positions = [*seen["P1"].values(), *seen["P2"].values()]
    assert len(positions) == len(set(positions))  # nenhuma posição global repetida entre máquinas


def test_own_partition_requires_the_salt(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="partition_salt"):
        _config(tmp_path, "own_partition = true", run=_MEMBERS)
