from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from revarq.adapters.github.graphql.window_commit_source import GraphQLWindowCommitSource
from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.synchronized import (
    SynchronizedProgressStore,
    SynchronizedRecordReader,
    SynchronizedRecordWriter,
    SynchronizedRunLogger,
)
from revarq.adapters.vcs.git.git_cli_checkout import GitCliCheckout
from revarq.adapters.vcs.git.resilient_checkout import ResilientCheckout
from revarq.application.stage_options import StageOptions
from revarq.application.stages.aggregate_coupling import AggregateCoupling
from revarq.application.stages.analyze import Analyze
from revarq.application.stages.check_repository import CheckRepository
from revarq.application.stages.collect_pull_requests import CollectPullRequests
from revarq.application.stages.collect_releases import CollectReleases
from revarq.application.stages.collect_snapshots import CollectSnapshots
from revarq.application.stages.compute_delta import ComputeDelta
from revarq.application.stages.compute_metrics import ComputeMetrics
from revarq.application.stages.consolidate import Consolidate
from revarq.application.stages.extract_edges import ExtractEdges
from revarq.application.stages.select_repositories import SelectRepositories
from revarq.application.stages.validate_data import ValidateData
from revarq.config.app_config import AppConfig
from revarq.config.selection_config import SelectionConfig
from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.validation.snapshots_cover_the_grid import SnapshotsCoverTheGrid
from revarq.factories.container import Container, ContainerOverrides
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_snapshot_source import FakeWindowCommitSource
from tests.fakes.scenario import Scenario

_MEMBER = Member.P5
_GITHUB_STAGES = ["select_repositories", "collect_releases", "collect_pull_requests"]


class _RecordingTransport(httpx.BaseTransport):
    def __init__(self) -> None:
        self.closed = False

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    def close(self) -> None:
        self.closed = True


def _overrides() -> ContainerOverrides:
    scenario = Scenario()
    return ContainerOverrides(
        clock=FakeClock(),
        search=scenario.search,
        info=scenario.info,
        releases=scenario.releases,
        pull_requests=scenario.pr_source,
        checkout=scenario.checkout,
        extractors=lambda _language: scenario.extractor,
        detectors=lambda _language: scenario.detector,
    )


def _container(tmp_path: Path) -> Container:
    return Container(build_app_config(tmp_path, _MEMBER), {}, _overrides())


def test_every_stage_method_returns_its_stage(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        assert isinstance(container.select_repositories(), SelectRepositories)
        assert isinstance(container.collect_releases(), CollectReleases)
        assert isinstance(container.check_repository(), CheckRepository)
        assert isinstance(container.collect_pull_requests(), CollectPullRequests)
        assert isinstance(container.extract_edges(), ExtractEdges)
        assert isinstance(container.aggregate_coupling(), AggregateCoupling)
        assert isinstance(container.compute_delta(), ComputeDelta)
        assert isinstance(container.validate_data(), ValidateData)
        assert isinstance(container.consolidate(), Consolidate)
        assert isinstance(container.compute_metrics(), ComputeMetrics)
        assert isinstance(container.analyze(), Analyze)


def test_stages_that_do_not_use_github_work_without_tokens_or_overrides(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)

    with Container(config, {}) as container:
        assert isinstance(container.check_repository(), CheckRepository)
        assert isinstance(container.extract_edges(), ExtractEdges)
        assert isinstance(container.aggregate_coupling(), AggregateCoupling)
        assert isinstance(container.compute_delta(), ComputeDelta)
        assert isinstance(container.validate_data(), ValidateData)
        assert isinstance(container.consolidate(), Consolidate)
        assert isinstance(container.compute_metrics(), ComputeMetrics)
        assert isinstance(container.analyze(), Analyze)


@pytest.mark.parametrize("stage", _GITHUB_STAGES)
def test_stages_that_use_github_ask_for_the_tokens(tmp_path: Path, stage: str) -> None:
    config = build_app_config(tmp_path, _MEMBER)

    with (
        Container(config, {}) as container,
        pytest.raises(ConfigurationError, match="GITHUB_TOKENS"),
    ):
        getattr(container, stage)()


def test_github_stages_share_one_client_that_is_closed_on_exit(tmp_path: Path) -> None:
    transport = _RecordingTransport()
    config = build_app_config(tmp_path, _MEMBER)
    overrides = ContainerOverrides(clock=FakeClock(), transport=transport)

    with Container(config, {"GITHUB_TOKENS": "token-1"}, overrides) as container:
        assert isinstance(container.collect_releases(), CollectReleases)
        assert isinstance(container.select_repositories(), SelectRepositories)
        assert not transport.closed

    assert transport.closed


def test_close_is_safe_when_no_client_was_opened(tmp_path: Path) -> None:
    container = _container(tmp_path)

    container.close()
    container.close()


def test_default_checkout_is_gated_with_the_configured_limits(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    extractors = replace(config.extractors, git_concurrency=3, git_retries=4)
    config = replace(config, extractors=extractors)
    sleeper = FakeSleeper(FakeClock())

    with Container(config, {}, ContainerOverrides(sleeper=sleeper)) as container:
        checkout = container.checkout

        assert isinstance(checkout, ResilientCheckout)
        network = checkout.network
        assert network._max_attempts == 4
        assert [network._gate.acquire(blocking=False) for _ in range(4)] == [
            True,
            True,
            True,
            False,
        ]
        assert isinstance(checkout._inner, GitCliCheckout)
        assert network._sleeper is sleeper


def test_an_overridden_checkout_is_used_as_is(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        assert not isinstance(container.checkout, ResilientCheckout)


def test_unknown_storage_adapter_is_a_configuration_error(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    config = replace(config, storage=replace(config.storage, adapter="nope"))

    with Container(config, {}) as container, pytest.raises(ConfigurationError, match="nope"):
        container.consolidate()


def test_failure_reasons_come_from_the_progress_of_the_stage(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        container.progress.mark("stage-a", "unit-1", ProgressStatus.FAILURE, "boom")
        container.progress.mark("stage-a", "unit-2", ProgressStatus.OK)
        container.progress.mark("stage-b", "unit-3", ProgressStatus.FAILURE, "other")
        container.progress.mark("stage-a", "unit-4", ProgressStatus.FAILURE)

        reasons = container.failure_reasons("stage-a")

    assert reasons == {"unit-1": "boom", "unit-4": "no reason recorded"}


def test_logger_writes_to_the_member_log_file(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        container.logger.info("hello")
        path = container.paths.log_file(_MEMBER)

    assert "INFO" in path.read_text(encoding="utf-8")
    assert "hello" in path.read_text(encoding="utf-8")


_MEMBERS_OF = {
    Language.TYPESCRIPT: (Member.P3, Member.P4),
    Language.PYTHON: (Member.P5, Member.P6),
}


def _candidate(language: Language, number: int) -> CandidateRecord:
    repo = RepoId("acme", f"{language.value}-{number}")
    return CandidateRecord(repo, language, True, None, 6, 2000, 0.9, 0.1)


def test_the_draw_writes_the_member_files_with_their_positions(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER)
    selection = SelectionConfig(starters_per_language=2, reserves_per_language=2)
    config = replace(config, selection=selection)
    candidates = [_candidate(lang, number) for lang in Language for number in range(4)]

    with Container(config, {}, _overrides()) as container:
        container.storage.writer(CANDIDATES_SCHEMA, _MEMBER.value).overwrite(candidates)
        current = frozenset(candidate.repo_id for candidate in candidates)
        summary = container.draw_repositories().run(StageOptions(), current)

        assert summary.completed == ("sorteio",)
        for language, (first, second) in _MEMBERS_OF.items():
            for member, positions in ((first, {1, 3}), (second, {2, 4})):
                records = container.storage.reader(REPOS_SCHEMA, member.value).read_all()
                assert {record.draw_position for record in records} == positions
                assert {record.member for record in records} == {member}
                assert {record.language for record in records} == {language}
                starters = {
                    r.draw_position for r in records if r.status is RepositoryStatus.STARTER
                }
                assert starters == positions & {1, 2}


def _write_roster(container: Container, languages: list[Language]) -> None:
    records = [
        RepositoryRecord(
            RepoId("acme", f"repo-{number}"), _MEMBER, language, RepositoryStatus.STARTER
        )
        for number, language in enumerate(languages)
    ]
    container.storage.writer(REPOS_SCHEMA, _MEMBER.value).overwrite(records)


def test_a_roster_with_two_languages_fails_when_the_pull_request_stage_is_built(
    tmp_path: Path,
) -> None:
    with _container(tmp_path) as container:
        _write_roster(container, [Language.PYTHON, Language.TYPESCRIPT])

        with pytest.raises(ContractViolation, match="single language, found: python, typescript"):
            container.collect_pull_requests()


def test_an_empty_roster_still_builds_the_pull_request_stage(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        assert isinstance(container.collect_pull_requests(), CollectPullRequests)


def test_analyze_reads_and_writes_inside_the_data_directory(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        stage = container.analyze()

        with pytest.raises(ContractViolation, match="run revarq-compute-metrics first"):
            stage.run()
        assert container.paths.analysis == container.paths.root / "analise"
        assert container.paths.charts == container.paths.root / "graficos"


def test_progress_and_logger_are_the_synchronized_decorators(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        assert isinstance(container.progress, SynchronizedProgressStore)
        assert isinstance(container.logger, SynchronizedRunLogger)
        assert hasattr(container.logger, "timing")


def test_stages_receive_synchronized_readers_and_writers(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        releases = container.collect_releases()
        edges = container.extract_edges()
        draw = container.draw_repositories()

    assert isinstance(releases._roster_reader, SynchronizedRecordReader)
    assert isinstance(releases._writer, SynchronizedRecordWriter)
    assert hasattr(edges._edges, "replace_matching_many")
    assert isinstance(edges._inputs.pull_requests, SynchronizedRecordReader)
    assert all(isinstance(writer, SynchronizedRecordWriter) for writer in draw._writers.values())


def test_stages_that_run_before_the_first_worker_build_the_github_sources_up_front(
    tmp_path: Path,
) -> None:
    transport = _RecordingTransport()
    config = build_app_config(tmp_path, _MEMBER)
    overrides = ContainerOverrides(clock=FakeClock(), transport=transport)

    with Container(config, {"GITHUB_TOKENS": "token-1"}, overrides) as container:
        container.select_repositories()

        for name in ("_info_source", "_release_source", "_pull_request_source"):
            assert name in vars(container), name


def _request(scope: str = "acme__widgets") -> HttpRequest:
    return HttpRequest(
        method="POST",
        url="https://api.github.com/graphql",
        scope=scope,
        json_body={"query": "{a}"},
    )


def test_metrics_are_none_when_github_was_not_used(tmp_path: Path) -> None:
    with _container(tmp_path) as container:
        assert container.http_metrics() is None


def test_metrics_count_a_real_request_then_a_cache_hit(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": {"ok": True}})

    config = build_app_config(tmp_path, _MEMBER)
    overrides = ContainerOverrides(
        clock=FakeClock(), transport=httpx.MockTransport(handler), sleeper=None
    )
    with Container(config, {"GITHUB_TOKENS": "token-1"}, overrides) as container:
        client = container.github._context.http
        client.send(_request())
        first = container.http_metrics()
        client.send(_request())
        second = container.http_metrics()

    assert len(seen) == 1
    assert first is not None
    assert (first.requests, first.network_requests, first.cache_hits) == (1, 1, 0)
    assert second is not None
    assert (second.requests, second.network_requests, second.cache_hits) == (2, 1, 1)


def test_waits_are_counted_by_the_metered_sleepers(tmp_path: Path) -> None:
    calls = {"count": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(503) if calls["count"] == 1 else httpx.Response(200, json={})

    clock = FakeClock()
    config = build_app_config(tmp_path, _MEMBER)
    overrides = ContainerOverrides(
        clock=clock, sleeper=FakeSleeper(clock), transport=httpx.MockTransport(handler)
    )
    with Container(config, {"GITHUB_TOKENS": "token-1"}, overrides) as container:
        container.github._context.http.send(_request())
        snapshot = container.http_metrics()

    assert snapshot is not None
    assert snapshot.retry_waits == 1
    assert snapshot.rate_limit_waits == 0


def test_collect_snapshots_needs_the_study_window_end(tmp_path: Path) -> None:
    with (
        _container(tmp_path) as container,
        pytest.raises(ConfigurationError, match=r"study\.window_end is required"),
    ):
        container.collect_snapshots()


def test_collect_snapshots_uses_the_configured_grid_and_the_overridden_source(
    tmp_path: Path,
) -> None:
    config = build_app_config(tmp_path, _MEMBER, window_end="2024-12-31")
    source = FakeWindowCommitSource({})
    overrides = replace(_overrides(), window_commits=source)

    with Container(config, {}, overrides) as container:
        stage = container.collect_snapshots()

    assert isinstance(stage, CollectSnapshots)
    assert stage._source is source
    assert stage._grid == config.study.grid()
    assert isinstance(stage._writer, SynchronizedRecordWriter)


def test_collect_snapshots_asks_for_the_tokens_without_an_override(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER, window_end="2024-12-31")

    with (
        Container(config, {}) as container,
        pytest.raises(ConfigurationError, match="GITHUB_TOKENS"),
    ):
        container.collect_snapshots()


def test_the_default_window_commit_source_is_the_graphql_one(tmp_path: Path) -> None:
    config = build_app_config(tmp_path, _MEMBER, window_end="2024-12-31")
    transport = _RecordingTransport()
    overrides = ContainerOverrides(clock=FakeClock(), transport=transport)

    with Container(config, {"GITHUB_TOKENS": "token-1"}, overrides) as container:
        stage = container.collect_snapshots()

    assert isinstance(stage._source, GraphQLWindowCommitSource)


def test_validation_gets_the_grid_only_when_it_is_configured(tmp_path: Path) -> None:
    (tmp_path / "plain").mkdir()
    (tmp_path / "studied").mkdir()
    plain = build_app_config(tmp_path / "plain", _MEMBER)
    studied = build_app_config(tmp_path / "studied", _MEMBER, window_end="2024-12-31")

    assert _snapshot_rule(plain)._grid is None
    assert _snapshot_rule(studied)._grid == studied.study.grid()


def _snapshot_rule(config: AppConfig) -> SnapshotsCoverTheGrid:
    with Container(config, {}) as container:
        rules = container.validate_data()._rules
    return next(rule for rule in rules if isinstance(rule, SnapshotsCoverTheGrid))
