from typing import Any

import pytest

from revarq.application.stages.compute_metrics import ComputeMetrics, MetricsInputs, MetricsOutputs
from revarq.application.stages.consolidate import Consolidate
from revarq.domain.errors import ContractViolation
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.window_index import WindowIndex
from revarq.ports.consolidation_file import ConsolidationFile
from tests.fakes.contract_builders import (
    coupling,
    delta,
    pull_request_record,
    releases,
    repository,
)
from tests.fakes.in_memory_records import InMemoryRecords

REJECTED = RepositoryStatus.REJECTED


def _file(
    name: str, records: list[Any], key_of: Any
) -> tuple[ConsolidationFile[Any], InMemoryRecords[Any]]:
    source = InMemoryRecords(records)
    target: InMemoryRecords[Any] = InMemoryRecords()
    file = ConsolidationFile(
        name,
        lambda member: source if member is Member.P1 else InMemoryRecords(),
        key_of,
        lambda record: record.repo_id,
        target,
    )
    return file, target


def _repo(record: Any) -> tuple[str, ...]:
    return (record.repo_id.value,)


def _pr_key(record: Any) -> tuple[str, ...]:
    return (record.repo_id.value, str(record.pr_id))


def _stage(
    prs: list[PullRequestRecord],
    release_records: list[ReleaseRecord],
) -> tuple[
    ComputeMetrics,
    InMemoryRecords[PullRequestMetricsRecord],
    InMemoryRecords[ReleaseMetricsRecord],
]:
    pr_target: InMemoryRecords[PullRequestMetricsRecord] = InMemoryRecords()
    release_target: InMemoryRecords[ReleaseMetricsRecord] = InMemoryRecords()
    couplings: list[CouplingRecord] = [coupling(0, instability=0.5), coupling(1, instability=0.75)]
    deltas: list[DeltaRecord] = [delta(1, delta_i=0.25, delta_relative=0.25)]
    stage = ComputeMetrics(
        MetricsInputs(
            InMemoryRecords(prs),
            InMemoryRecords(deltas),
            InMemoryRecords(couplings),
            InMemoryRecords(release_records),
        ),
        MetricsOutputs(pr_target, release_target),
    )
    return stage, pr_target, release_target


def test_writes_pull_request_and_release_metrics() -> None:
    prs = [pull_request_record(1, window=WindowIndex(1)), pull_request_record(2)]
    stage, pr_target, release_target = _stage(prs, list(releases(2)))

    stage.run()

    written_prs = pr_target.read_all()
    assert [(m.pr_id, m.delta_i) for m in written_prs] == [(1, 0.25), (2, None)]
    written_releases = release_target.read_all()
    assert [(m.release_index.label, m.asi) for m in written_releases] == [("R0", 0.5), ("R1", 0.75)]
    assert written_releases[1].delta_i_release == 0.25
    assert written_releases[0].mean_sar_period is None
    assert written_releases[1].mean_sar_period == 0.0


def test_empty_consolidated_pull_requests_ask_for_consolidation_first() -> None:
    stage, pr_target, release_target = _stage([], list(releases(2)))

    with pytest.raises(ContractViolation, match=r"run revarq-consolidate first.*revarq-validate"):
        stage.run()

    assert pr_target.read_all() == []
    assert release_target.read_all() == []


def test_empty_consolidated_releases_ask_for_consolidation_first() -> None:
    stage, _, _ = _stage([pull_request_record(1)], [])

    with pytest.raises(ContractViolation, match=r"run revarq-consolidate first.*revarq-validate"):
        stage.run()


def test_rejected_repositories_do_not_reach_the_metrics() -> None:
    repos_file, _ = _file("repos", [repository("a/ok"), repository("b/no", status=REJECTED)], _repo)
    pr_file, consolidated_prs = _file(
        "pr_dados", [pull_request_record(1, "a/ok"), pull_request_record(1, "b/no")], _pr_key
    )
    release_file, consolidated_releases = _file(
        "releases",
        [*releases(2, "a/ok"), *releases(2, "b/no")],
        lambda r: (r.repo_id.value, r.release_index.label),
    )
    Consolidate([pr_file, release_file], repos_file, InMemoryRecords()).run()
    pr_target: InMemoryRecords[PullRequestMetricsRecord] = InMemoryRecords()
    release_target: InMemoryRecords[ReleaseMetricsRecord] = InMemoryRecords()
    stage = ComputeMetrics(
        MetricsInputs(
            consolidated_prs,
            InMemoryRecords(),
            InMemoryRecords(),
            consolidated_releases,
        ),
        MetricsOutputs(pr_target, release_target),
    )

    stage.run()

    assert {m.repo_id.value for m in pr_target.read_all()} == {"a__ok"}
    assert {m.repo_id.value for m in release_target.read_all()} == {"a__ok"}
