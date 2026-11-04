from collections.abc import Callable

import pytest

from revarq.application.stages.consolidate import Consolidate
from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.prefix_coverage import PrefixCoverage
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.ports.consolidation_file import ConsolidationFile
from tests.fakes.contract_builders import delta, pull_request_record, repository
from tests.fakes.in_memory_records import InMemoryRecords


def _file[R](
    name: str,
    owned: dict[Member, list[R]],
    key_of: Callable[[R], tuple[str, ...]],
    repo_of: Callable[[R], RepoId],
) -> tuple[ConsolidationFile[R], InMemoryRecords[R]]:
    sources = {member: InMemoryRecords(records) for member, records in owned.items()}
    target: InMemoryRecords[R] = InMemoryRecords()
    file = ConsolidationFile(
        name,
        lambda member: sources.get(member, InMemoryRecords()),
        key_of,
        repo_of,
        target,
    )
    return file, target


def _repos_file(
    owned: dict[Member, list[RepositoryRecord]],
) -> tuple[ConsolidationFile[RepositoryRecord], InMemoryRecords[RepositoryRecord]]:
    return _file("repos", owned, lambda r: (r.repo_id.value,), lambda r: r.repo_id)


def _pr_file(
    owned: dict[Member, list[PullRequestRecord]],
) -> tuple[ConsolidationFile[PullRequestRecord], InMemoryRecords[PullRequestRecord]]:
    return _file("pr_dados", owned, lambda r: (r.repo_id.value, str(r.pr_id)), lambda r: r.repo_id)


def _delta_file(
    owned: dict[Member, list[DeltaRecord]],
) -> tuple[ConsolidationFile[DeltaRecord], InMemoryRecords[DeltaRecord]]:
    return _file("delta_pr", owned, lambda r: (r.repo_id.value, str(r.pr_id)), lambda r: r.repo_id)


def test_joins_the_files_of_every_member() -> None:
    repos_file, repos_target = _repos_file(
        {Member.P1: [repository("a/one")], Member.P3: [repository("c/three")]}
    )
    pr_file, pr_target = _pr_file(
        {
            Member.P1: [pull_request_record(1, "a/one")],
            Member.P3: [pull_request_record(1, "c/three"), pull_request_record(2, "c/three")],
        }
    )
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    Consolidate([pr_file], repos_file, final).run()

    assert [r.repo_id.value for r in repos_target.read_all()] == ["a__one", "c__three"]
    assert [(p.repo_id.value, p.pr_id) for p in pr_target.read_all()] == [
        ("a__one", 1),
        ("c__three", 1),
        ("c__three", 2),
    ]


def test_a_key_repeated_across_members_aborts_and_names_them() -> None:
    repos_file, repos_target = _repos_file({Member.P1: [repository("a/one")]})
    pr_file, pr_target = _pr_file(
        {
            Member.P2: [pull_request_record(5, "x/y")],
            Member.P4: [pull_request_record(5, "x/y")],
        }
    )
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    with pytest.raises(ContractViolation, match=r"pr_dados.*x__y,5.*P2, P4"):
        Consolidate([pr_file], repos_file, final).run()

    assert repos_target.read_all() == []
    assert pr_target.read_all() == []
    assert final.read_all() == []


def test_a_key_repeated_inside_one_member_is_also_a_conflict() -> None:
    file, _ = _delta_file({Member.P6: [delta(1), delta(1)]})
    repos_file, _ = _repos_file({})
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    with pytest.raises(ContractViolation, match=r"delta_pr.*o__r,1.*P6, P6"):
        Consolidate([file], repos_file, final).run()


def test_repos_final_has_only_the_starters() -> None:
    starter = repository("a/starter")
    reserve = repository("b/reserve", status=RepositoryStatus.RESERVE)
    rejected = repository("c/rejected", status=RepositoryStatus.REJECTED)
    failed = repository("d/failed", status=RepositoryStatus.EXTRACTOR_FAILURE)
    repos_file, repos_target = _repos_file(
        {Member.P1: [reserve, starter], Member.P2: [rejected, failed]}
    )
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords([repository("z/stale")])

    Consolidate([], repos_file, final).run()

    assert final.read_all() == [starter]
    assert len(repos_target.read_all()) == 4


def test_files_keep_only_repositories_of_the_final_study_set() -> None:
    starter = repository("a/starter")
    rejected = repository("b/rejected", status=RepositoryStatus.REJECTED)
    reserve = repository("c/reserve", status=RepositoryStatus.RESERVE)
    repos_file, repos_target = _repos_file({Member.P1: [starter, rejected, reserve]})
    pr_file, pr_target = _pr_file(
        {
            Member.P1: [
                pull_request_record(1, "a/starter"),
                pull_request_record(1, "b/rejected"),
                pull_request_record(1, "c/reserve"),
            ]
        }
    )
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    Consolidate([pr_file], repos_file, final).run()

    assert len(repos_target.read_all()) == 3
    assert [p.repo_id.value for p in pr_target.read_all()] == ["a__starter"]


def test_a_conflict_in_a_dropped_repository_still_aborts() -> None:
    rejected = repository("b/rejected", status=RepositoryStatus.REJECTED)
    repos_file, _ = _repos_file({Member.P1: [rejected]})
    pr_file, pr_target = _pr_file(
        {
            Member.P1: [pull_request_record(1, "b/rejected")],
            Member.P2: [pull_request_record(1, "b/rejected")],
        }
    )
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    with pytest.raises(ContractViolation, match="P1, P2"):
        Consolidate([pr_file], repos_file, final).run()

    assert pr_target.read_all() == []


def test_the_repositories_file_cannot_also_be_a_plain_file() -> None:
    repos_file, _ = _repos_file({})
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    with pytest.raises(ContractViolation, match="repos"):
        Consolidate([repos_file], repos_file, final)


def _coverage(prefix: int, approved: tuple[str, ...]) -> PrefixCoverage:
    return PrefixCoverage(
        target=5,
        approved=len(approved),
        prefix=prefix,
        frontiers={},
        short={},
        duplicates_dropped=0,
        approved_in_prefix=tuple(RepoId.from_full_name(name) for name in approved),
    )


def test_an_approved_repository_of_the_prefix_without_a_roster_row_is_refused() -> None:
    repos_file, repos_target = _repos_file({Member.P1: [repository("a/one", draw_position=3)]})
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    with pytest.raises(ContractViolation, match=r"no roster row.*b__two"):
        Consolidate([], repos_file, final, guard=lambda: _coverage(8, ("a/one", "b/two"))).run()

    assert repos_target.read_all() == []  # nada gravado
    assert final.read_all() == []


def test_with_a_global_prefix_only_the_repositories_inside_it_are_consolidated() -> None:
    inside = repository("a/one", draw_position=3)
    edge = repository("b/two", draw_position=15)
    outside = repository("c/three", draw_position=16)
    repos_file, repos_target = _repos_file({Member.P1: [inside, outside], Member.P2: [edge]})
    pr_file, pr_target = _pr_file(
        {
            Member.P1: [pull_request_record(1, "a/one"), pull_request_record(1, "c/three")],
            Member.P2: [pull_request_record(7, "b/two")],
        }
    )
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    Consolidate([pr_file], repos_file, final, guard=lambda: _coverage(15, ("a/one", "b/two"))).run()

    assert [r.repo_id.value for r in repos_target.read_all()] == ["a__one", "b__two"]
    assert [r.repo_id.value for r in final.read_all()] == ["a__one", "b__two"]
    assert [(p.repo_id.value, p.pr_id) for p in pr_target.read_all()] == [
        ("a__one", 1),
        ("b__two", 7),
    ]


def test_a_guard_without_prefix_keeps_every_repository() -> None:
    repos_file, repos_target = _repos_file({Member.P1: [repository("a/one", draw_position=900)]})
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()

    Consolidate([], repos_file, final, guard=lambda: None).run()

    assert [r.repo_id.value for r in repos_target.read_all()] == ["a__one"]


def test_the_freshness_check_runs_with_the_prefix_before_anything_is_written() -> None:
    repos_file, repos_target = _repos_file({Member.P1: [repository("a/one", draw_position=3)]})
    final: InMemoryRecords[RepositoryRecord] = InMemoryRecords()
    seen: list[int | None] = []

    def refuse(prefix: int | None) -> None:
        seen.append(prefix)
        raise ContractViolation("stale evidence")

    with pytest.raises(ContractViolation, match="stale evidence"):
        Consolidate(
            [], repos_file, final, guard=lambda: _coverage(15, ("a/one",)), freshness=refuse
        ).run()

    assert seen == [15]
    assert repos_target.read_all() == []
