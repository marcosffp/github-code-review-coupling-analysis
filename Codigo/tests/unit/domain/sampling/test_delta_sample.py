from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.sampling.delta_sample import select_delta_sample
from revarq.domain.sampling.seeded_sampler import SeededSampler
from tests.fakes.contract_builders import pull_request_detail_fields


def _record(
    pr_id: int, modules: tuple[str, ...] = ("core",), repo: str = "requests"
) -> PullRequestRecord:
    return PullRequestRecord(
        repo_id=RepoId("psf", repo),
        pr_id=pr_id,
        member=Member.P1,
        window=WindowIndex(1),
        created_at=datetime(2024, 1, 1, tzinfo=UTC),
        merged_at=datetime(2024, 1, 2, tzinfo=UTC),
        merge_commit_sha=Sha("a" * 40),
        parent_sha=Sha("b" * 40),
        author_login="alice",
        author_is_bot=False,
        author_is_ai_agent=False,
        reviewer_count=1,
        had_human_review=True,
        comment_count=1,
        iteration_count=0,
        merge_time_hours=24.0,
        changed_files=1,
        production_files=1,
        discussed_files=0,
        changed_lines=1,
        pr_type=PullRequestType.FIX,
        touched_modules=modules,
        touched_module_count=len(modules),
        total_modules=3,
        in_delta_sample=False,
        **pull_request_detail_fields(),
    )


def test_only_pull_requests_touching_a_module_are_candidates() -> None:
    records = [_record(1, ()), _record(2), _record(3, ()), _record(4)]

    chosen = select_delta_sample(records, 3, SeededSampler(7))

    assert chosen == frozenset({2, 4})


def test_selects_the_requested_size() -> None:
    records = [_record(number) for number in range(1, 11)]

    chosen = select_delta_sample(records, 3, SeededSampler(7))

    assert len(chosen) == 3
    assert chosen <= {record.pr_id for record in records}


def test_result_does_not_depend_on_input_order() -> None:
    records = [_record(number) for number in range(1, 21)]

    forward = select_delta_sample(records, 3, SeededSampler(42))
    backward = select_delta_sample(records[::-1], 3, SeededSampler(42))

    assert forward == backward


def test_same_seed_gives_same_result() -> None:
    records = [_record(number) for number in range(1, 21)]

    assert select_delta_sample(records, 3, SeededSampler(1)) == select_delta_sample(
        records, 3, SeededSampler(1)
    )


def test_fewer_candidates_than_size_returns_all() -> None:
    records = [_record(5), _record(6), _record(7, ())]

    assert select_delta_sample(records, 3, SeededSampler(1)) == frozenset({5, 6})


def test_no_records_gives_empty_selection() -> None:
    assert select_delta_sample([], 3, SeededSampler(1)) == frozenset()


def test_negative_size_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="size"):
        select_delta_sample([_record(1)], -1, SeededSampler(1))


def test_records_from_more_than_one_repository_are_rejected() -> None:
    records = [_record(1, repo="requests"), _record(2, repo="flask")]

    with pytest.raises(ContractViolation, match="repo_id"):
        select_delta_sample(records, 1, SeededSampler(1))


def test_duplicate_pr_ids_are_rejected() -> None:
    with pytest.raises(ContractViolation, match="duplicate"):
        select_delta_sample([_record(1), _record(1)], 1, SeededSampler(1))
