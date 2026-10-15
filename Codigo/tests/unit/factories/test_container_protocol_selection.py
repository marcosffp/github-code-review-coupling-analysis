import contextlib
import re
from collections.abc import Collection
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from revarq.adapters.storage.schemas.candidate_measures import CANDIDATE_MEASURES_SCHEMA
from revarq.adapters.storage.schemas.candidate_structure import CANDIDATE_STRUCTURE_SCHEMA
from revarq.adapters.storage.schemas.candidates_rejected import CANDIDATE_REJECTIONS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.application.selection.shuffled_walk import ShuffledWalk
from revarq.application.selection.structure_probe import StructureProbe
from revarq.application.stage_options import StageOptions
from revarq.application.stages.select_repositories import SelectRepositories
from revarq.config.app_config import AppConfig
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError, ListExhausted
from revarq.domain.models.candidate_list_entry import CandidateQuery
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.language import Language
from revarq.domain.models.measures_record import MeasuresRecord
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
from tests.fakes.fake_funnel_evidence import passing_metadata
from tests.fakes.scenario import Scenario
from tests.fakes.structure_builders import structure_measures

_RELAXED = """
min_window_prs = 0
min_median_reviewed_per_window = 0
max_low_window_fraction = 1.0
min_human_review_ratio = 0.0
min_inline_ratio = 0.0
min_conforming_merge_ratio = 0.0
"""


def _config(
    tmp_path: Path, selection: str = "", run: str = "", study: bool = True, windows: int = 4
) -> AppConfig:
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    text = re.sub(r'^data_dir = "[^"]*"', 'data_dir = "data"', text, flags=re.MULTILINE)
    text = re.sub(r'^adapter = "[^"]*"', 'adapter = "csv"', text, flags=re.MULTILINE)
    text = text.replace('member = "P1"', f'member = "P1"\n{run}', 1)
    text = text.replace("delta_sample_size = 3", f"delta_sample_size = 3\n{selection}", 1)
    if study:
        text += f'\n[study]\nwindow_end = "2024-12-31"\nwindow_count = {windows}\n'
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
        return passing_metadata(repo_id=repo)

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
        return (pull_request(files=(ChangedFile("pkg/a.py", 1, 0),)),)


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
        assert isinstance(container.select_repositories(), ShuffledWalk)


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
        assert isinstance(container.select_repositories(), ShuffledWalk)


def test_the_walk_selects_a_roster_for_the_configured_members(tmp_path: Path) -> None:
    selection = f"target_per_language = 2\n{_RELAXED}"
    config = _config(tmp_path, selection, run='members = ["P1", "ana", "bia"]')
    search = _Search(6)

    with Container(config, {}, _overrides(search)) as container:
        summary = container.select_repositories().run(StageOptions())
        stored = {
            member: container.storage.reader(REPOS_SCHEMA, member.value).read_all()
            for member in config.run.members
        }

    assert not summary.has_failures
    assert config.run.members == (Member.P1, Member("ana"), Member("bia"))
    assert sorted(len(records) for records in stored.values()) == [0, 2, 2]
    assert [len(stored[Member.P1]), len(stored[Member("ana")])] == [2, 2]
    assert search.queries == 2  # uma consulta por linguagem


def test_the_walk_reports_a_list_that_ends_early(tmp_path: Path) -> None:
    config = _config(tmp_path, f"target_per_language = 5\n{_RELAXED}")

    with (
        Container(config, {}, _overrides(_Search(3))) as container,
        pytest.raises(ListExhausted, match="list_dates"),
    ):
        container.select_repositories().run(StageOptions())


def test_the_used_repositories_are_dropped_from_the_list(tmp_path: Path) -> None:
    used = tmp_path / "old.csv"
    used.write_text("repo_id\nacme__py-00\nacme__ty-00\n", encoding="utf-8")
    selection = f'target_per_language = 3\nexcluded_repos_file = "old.csv"\n{_RELAXED}'
    config = _config(tmp_path, selection)
    assert config.selection.excluded_repos_file == used.resolve()

    with (
        Container(config, {}, _overrides(_Search(3))) as container,
        pytest.raises(ListExhausted, match="2 accepted of 3"),  # restam 2 por linguagem
    ):
        container.select_repositories().run(StageOptions())


def test_the_structure_gate_is_the_last_criterion_of_the_walk(tmp_path: Path) -> None:
    config = _config(tmp_path, f"target_per_language = 2\n{_RELAXED}")
    names = [f"{prefix}-{number:02d}" for prefix in ("py", "ty") for number in range(6)]
    assessor = _Assessor(frozenset(RepoId("acme", name) for name in names))

    with Container(config, {}, _overrides(_Search(6), assessor)) as container:
        with pytest.raises(ListExhausted, match="0 accepted of 2"):
            container.select_repositories().run(StageOptions())
        rejected = container.storage.reader(CANDIDATE_REJECTIONS_SCHEMA, "P1").read_all()
        measured = container.storage.reader(CANDIDATE_STRUCTURE_SCHEMA, "P1").read_all()

    assert {r.criterion for r in rejected} == {"estrutura"}
    assert len(rejected) == len(measured) == 12
    assert {row.passed for row in measured} == {False}


class _Counted:
    """Soma as chamadas às fontes caras de uma execução."""

    def __init__(self) -> None:
        self.counts = 0
        self.prs = 0
        self.commits = 0


def _counted_overrides(calls: _Counted) -> ContainerOverrides:
    class Counts(_Counts):
        def merged_count_between(self, repo: RepoId, start: datetime, end: datetime) -> int:
            calls.counts += 1
            return super().merged_count_between(repo, start, end)

    class Commits(_Commits):
        def commit_counts(self, repo: RepoId, start: datetime, end: datetime) -> CommitCounts:
            calls.commits += 1
            return super().commit_counts(repo, start, end)

    class PullRequests(_PullRequests):
        def merged_between(self, *args: object, **kwargs: object) -> tuple[PullRequest, ...]:
            calls.prs += 1
            return super().merged_between(*args, **kwargs)  # type: ignore[arg-type]

    base = _overrides(_Search(2))
    return ContainerOverrides(
        clock=base.clock,
        search=base.search,
        releases=base.releases,
        candidate_search=base.candidate_search,
        merged_counts=Counts(),
        commit_activity=Commits(),
        info=base.info,
        pull_requests=PullRequests(),
        window_commits=base.window_commits,
        structure_assessor=base.structure_assessor,
    )


def _walk(config: AppConfig, calls: _Counted, force: bool = False) -> list[str]:
    with Container(config, {}, _counted_overrides(calls)) as container:
        with contextlib.suppress(ListExhausted):
            container.select_repositories().run(StageOptions(force=force))
        rejected = container.storage.reader(CANDIDATE_REJECTIONS_SCHEMA, "P1").read_all()
    return sorted({record.criterion for record in rejected})


def test_a_second_run_with_other_thresholds_reuses_the_measures_without_the_api(
    tmp_path: Path,
) -> None:
    first = _Counted()
    _walk(_config(tmp_path, f"target_per_language = 2\n{_RELAXED}"), first)
    assert (first.counts, first.prs, first.commits) > (0, 0, 0)
    assert min(first.counts, first.prs, first.commits) > 0

    stricter = _RELAXED.replace("min_human_review_ratio = 0.0", "min_human_review_ratio = 0.99")
    second = _Counted()
    criteria = _walk(_config(tmp_path, f"target_per_language = 2\n{stricter}"), second, force=True)

    assert criteria == ["R1"]  # o veredito mudou com o limiar
    assert (second.counts, second.prs, second.commits) == (0, 0, 0)
    measured = _read_measures(tmp_path)
    assert len(measured) == 4
    assert all(row.commits_total is not None for row in measured)


def test_a_different_study_grid_invalidates_the_cached_measures(tmp_path: Path) -> None:
    selection = f"target_per_language = 2\n{_RELAXED}"
    _walk(_config(tmp_path, selection), _Counted())

    other_grid = _Counted()
    _walk(_config(tmp_path, selection, windows=3), other_grid, force=True)

    assert min(other_grid.counts, other_grid.prs, other_grid.commits) > 0
    keys = {row.cache_key for row in _read_measures(tmp_path)}
    assert len(keys) == 1
    assert "/3/" in next(iter(keys))


def test_the_cache_can_be_turned_off(tmp_path: Path) -> None:
    selection = f"target_per_language = 2\nmeasures_cache = false\n{_RELAXED}"
    _walk(_config(tmp_path, selection), _Counted())

    again = _Counted()
    _walk(_config(tmp_path, selection), again, force=True)

    assert min(again.counts, again.prs) > 0
    assert _read_measures(tmp_path) == []


def _read_measures(tmp_path: Path) -> list[MeasuresRecord]:
    with Container(_config(tmp_path), {}, _overrides(_Search(1))) as container:
        return container.storage.reader(CANDIDATE_MEASURES_SCHEMA, "P1").read_all()
