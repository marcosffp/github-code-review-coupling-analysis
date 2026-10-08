import dataclasses
from datetime import UTC, datetime
from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from tests.fakes.contract_builders import pull_request_detail_fields


def _valid_fields() -> dict[str, Any]:
    return {
        "repo_id": RepoId("psf", "requests"),
        "pr_id": 42,
        "member": Member.P5,
        "window": WindowIndex(1),
        "created_at": datetime(2024, 1, 1, tzinfo=UTC),
        "merged_at": datetime(2024, 1, 3, tzinfo=UTC),
        "merge_commit_sha": Sha("a" * 40),
        "parent_sha": Sha("b" * 40),
        "author_login": "alice",
        "author_is_bot": False,
        "author_is_ai_agent": False,
        "reviewer_count": 2,
        "had_human_review": True,
        "comment_count": 5,
        "iteration_count": 1,
        "merge_time_hours": 48.0,
        "changed_files": 4,
        "production_files": 3,
        "discussed_files": 2,
        "changed_lines": 120,
        "pr_type": PullRequestType.FIX,
        "touched_modules": ("core", "api"),
        "touched_module_count": 2,
        "total_modules": 7,
        "in_delta_sample": False,
        **pull_request_detail_fields(),
    }


def test_valid_record_is_created() -> None:
    record = PullRequestRecord(**_valid_fields())

    assert record.touched_module_count == 2


def test_rejects_a_blank_author_login() -> None:
    fields = _valid_fields() | {"author_login": " "}

    with pytest.raises(ContractViolation, match="author_login"):
        PullRequestRecord(**fields)


def test_rejects_merge_before_creation() -> None:
    fields = _valid_fields() | {"merged_at": datetime(2023, 12, 31, tzinfo=UTC)}

    with pytest.raises(ContractViolation, match="merged_at"):
        PullRequestRecord(**fields)


def test_rejects_more_production_than_changed_files() -> None:
    fields = _valid_fields() | {"production_files": 5}

    with pytest.raises(ContractViolation, match="production_files"):
        PullRequestRecord(**fields)


def test_rejects_more_discussed_than_production_files() -> None:
    fields = _valid_fields() | {"discussed_files": 4}

    with pytest.raises(ContractViolation, match="discussed_files"):
        PullRequestRecord(**fields)


def test_rejects_inconsistent_module_count() -> None:
    fields = _valid_fields() | {"touched_module_count": 3}

    with pytest.raises(ContractViolation, match="touched_module_count"):
        PullRequestRecord(**fields)


def test_rejects_naive_dates() -> None:
    fields = _valid_fields() | {"created_at": datetime(2024, 1, 1)}  # noqa: DTZ001

    with pytest.raises(ContractViolation, match="created_at"):
        PullRequestRecord(**fields)


def test_marking_delta_sample_returns_new_record() -> None:
    record = PullRequestRecord(**_valid_fields())

    sampled = dataclasses.replace(record, in_delta_sample=True)

    assert sampled.in_delta_sample is True
    assert record.in_delta_sample is False


@pytest.mark.parametrize(
    "field_name",
    [
        "pr_id",
        "reviewer_count",
        "comment_count",
        "iteration_count",
        "merge_time_hours",
        "changed_files",
        "production_files",
        "discussed_files",
        "changed_lines",
        "total_modules",
    ],
)
def test_rejects_negative_numeric_fields(field_name: str) -> None:
    fields = _valid_fields() | {field_name: -1}

    with pytest.raises(ContractViolation, match=field_name):
        PullRequestRecord(**fields)


def test_rejects_touched_modules_above_total() -> None:
    fields = _valid_fields() | {"total_modules": 1}

    with pytest.raises(ContractViolation, match="touched_module_count"):
        PullRequestRecord(**fields)


@pytest.mark.parametrize(
    "field_name", ["additions", "deletions", "total_changed_files", "commit_count"]
)
def test_rejects_negative_optional_counts_but_accepts_missing_ones(field_name: str) -> None:
    with pytest.raises(ContractViolation, match=field_name):
        PullRequestRecord(**(_valid_fields() | {field_name: -1}))

    assert getattr(PullRequestRecord(**(_valid_fields() | {field_name: None})), field_name) is None


@pytest.mark.parametrize("field_name", ["base_ref", "merged_by", "author_association"])
def test_rejects_blank_detail_text(field_name: str) -> None:
    with pytest.raises(ContractViolation, match=field_name):
        PullRequestRecord(**(_valid_fields() | {field_name: " "}))


def test_rejects_naive_review_dates() -> None:
    fields = _valid_fields() | {"first_review_at": datetime(2024, 1, 2)}  # noqa: DTZ001

    with pytest.raises(ContractViolation, match="first_review_at"):
        PullRequestRecord(**fields)


def test_fixed_window_defaults_to_empty_and_the_release_window_may_be_empty() -> None:
    assert PullRequestRecord(**_valid_fields()).fixed_window is None
    only_grid = PullRequestRecord(**(_valid_fields() | {"window": None, "fixed_window": 3}))

    assert (only_grid.window, only_grid.fixed_window) == (None, 3)


@pytest.mark.parametrize("value", [0, -1, True])
def test_rejects_a_fixed_window_below_one(value: int) -> None:
    with pytest.raises(ContractViolation, match="fixed_window"):
        PullRequestRecord(**(_valid_fields() | {"fixed_window": value}))
