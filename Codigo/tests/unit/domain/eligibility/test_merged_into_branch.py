import pytest

from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.errors import ContractViolation
from tests.fakes.builders import pull_request


def test_blank_branch_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="branch"):
        MergedIntoBranch(" ")


def test_reason() -> None:
    assert MergedIntoBranch("main").reason == "not_merged_into_default_branch"


def test_accepts_merged_pull_request_on_the_branch() -> None:
    assert MergedIntoBranch("main").accepts(pull_request())


def test_rejects_unmerged_pull_request() -> None:
    assert not MergedIntoBranch("main").accepts(pull_request(merged_at=None))


def test_rejects_other_base_branch() -> None:
    assert not MergedIntoBranch("main").accepts(pull_request(base_branch="develop"))


def test_branch_name_is_case_sensitive() -> None:
    assert not MergedIntoBranch("Main").accepts(pull_request(base_branch="main"))


def test_rejects_missing_merge_commit() -> None:
    assert not MergedIntoBranch("main").accepts(pull_request(merge_commit_sha=None))


def test_rejects_missing_parent() -> None:
    assert not MergedIntoBranch("main").accepts(pull_request(parent_sha=None))
