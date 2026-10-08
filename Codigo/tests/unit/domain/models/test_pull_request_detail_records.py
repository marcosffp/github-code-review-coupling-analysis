from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import AccountKind
from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.repo_id import RepoId
from revarq.domain.rules.file_classification import ExclusionReason
from tests.fakes.contract_builders import bundle, pull_request_record
from tests.fakes.detail_builders import (
    commit_row,
    conversation_row,
    file_row,
    inline_row,
    review_row,
)


def test_a_production_file_has_no_exclusion_reason_and_only_it() -> None:
    assert file_row().is_production
    with pytest.raises(ContractViolation, match="exclusion"):
        file_row(exclusion_reason=ExclusionReason.TEST)
    with pytest.raises(ContractViolation, match="exclusion"):
        file_row(is_production=False)


def test_only_a_production_file_has_an_owner_module() -> None:
    reason = ExclusionReason.TEST

    with pytest.raises(ContractViolation, match="module"):
        file_row(is_production=False, exclusion_reason=reason)
    assert file_row(module=None, is_production=False, exclusion_reason=reason).module is None


def test_a_file_rejects_negative_lines_and_blank_paths() -> None:
    with pytest.raises(ContractViolation):
        file_row(additions=-1)
    with pytest.raises(ContractViolation):
        file_row(path=" ")


@pytest.mark.parametrize(
    ("overrides", "counts"),
    [
        ({}, True),
        ({"author_is_bot": True}, False),
        ({"author_is_pr_author": True}, False),
        ({"author_login": "ghost", "author_kind": AccountKind.UNKNOWN}, False),
    ],
)
def test_a_comment_counts_as_human_when_not_bot_ghost_or_the_author(
    overrides: dict[str, Any], counts: bool
) -> None:
    assert inline_row(**overrides).counts_as_human_comment is counts
    assert conversation_row(**overrides).counts_as_human_comment is counts


def test_comments_accept_an_empty_body_but_not_a_blank_id() -> None:
    assert inline_row(body="").body == ""
    with pytest.raises(ContractViolation):
        inline_row(comment_id=" ")
    with pytest.raises(ContractViolation):
        conversation_row(comment_id="")
    with pytest.raises(ContractViolation):
        review_row(review_id="")


def test_a_comment_resolved_by_requires_resolved() -> None:
    with pytest.raises(ContractViolation, match="resolved"):
        inline_row(resolved_by="carol")


def test_a_commit_position_starts_at_one() -> None:
    with pytest.raises(ContractViolation, match="position"):
        commit_row(position=0)


def test_blank_logins_are_rejected() -> None:
    for build in (inline_row, conversation_row, review_row):
        with pytest.raises(ContractViolation):
            build(author_login=" ")


def test_a_bundle_requires_every_child_to_belong_to_its_pull_request() -> None:
    pr = pull_request_record(1, "o/r")

    assert bundle().pull_request == pr
    with pytest.raises(ContractViolation, match="pr_id"):
        PullRequestBundle(pr, (file_row(2),), (), (), (), ())
    with pytest.raises(ContractViolation, match="repo_id"):
        PullRequestBundle(pr, (), (), (), (conversation_row(full_name="x/y"),), ())
    assert RepoId("o", "r") == pr.repo_id
