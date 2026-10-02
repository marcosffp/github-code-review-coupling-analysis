from datetime import UTC, datetime

import pytest

from revarq.domain.errors import ContractViolation
from tests.fakes import builders


def test_merged_pull_request_is_merged() -> None:
    assert builders.pull_request().is_merged is True


def test_pull_request_without_merge_date_is_not_merged() -> None:
    assert builders.pull_request(merged_at=None).is_merged is False


def test_rejects_merge_before_creation() -> None:
    with pytest.raises(ContractViolation):
        builders.pull_request(
            created_at=datetime(2024, 1, 3, tzinfo=UTC),
            merged_at=datetime(2024, 1, 2, tzinfo=UTC),
        )


def test_rejects_number_zero() -> None:
    with pytest.raises(ContractViolation):
        builders.pull_request(number=0)


def test_rejects_naive_created_at() -> None:
    with pytest.raises(ContractViolation):
        builders.pull_request(created_at=datetime(2024, 1, 1))  # noqa: DTZ001


def test_rejects_naive_merged_at() -> None:
    with pytest.raises(ContractViolation):
        builders.pull_request(merged_at=datetime(2024, 1, 3))  # noqa: DTZ001


def test_builder_produces_valid_merged_pull_request() -> None:
    pr = builders.pull_request()

    assert pr.number == 1
    assert pr.title == "fix: x"
    assert pr.author == builders.account()
    assert pr.base_branch == "main"
    assert pr.is_merged


def test_auxiliary_builders_build_aware_objects() -> None:
    at = datetime(2024, 1, 2, tzinfo=UTC)

    assert builders.account("bob", bot=True).is_bot_type is True
    assert builders.review("bob", at, "ok").has_text is True
    assert builders.review_comment("bob", "a.py", at).path == "a.py"
    assert builders.conversation_comment("bob", at).author == builders.account("bob")
    assert builders.commit(at).sha.value == "c" * 40
    assert builders.changed_file("a.py").changed_lines == 1


@pytest.mark.parametrize("branch", ["", "  "])
def test_rejects_blank_base_branch(branch: str) -> None:
    with pytest.raises(ContractViolation):
        builders.pull_request(base_branch=branch)


def test_collections_given_as_lists_become_tuples_and_object_is_hashable() -> None:
    at = datetime(2024, 1, 2, tzinfo=UTC)
    pr = builders.pull_request(
        labels=["bug"],
        reviews=[builders.review("bob", at)],
        review_comments=[builders.review_comment("bob", "a.py", at)],
        conversation_comments=[builders.conversation_comment("bob", at)],
        commits=[builders.commit(at)],
        files=[builders.changed_file("a.py")],
    )

    assert isinstance(pr.labels, tuple)
    assert isinstance(pr.reviews, tuple)
    assert isinstance(pr.review_comments, tuple)
    assert isinstance(pr.conversation_comments, tuple)
    assert isinstance(pr.commits, tuple)
    assert isinstance(pr.files, tuple)
    assert isinstance(hash(pr), int)


def test_builder_rejects_unknown_field() -> None:
    with pytest.raises(TypeError):
        builders.pull_request(nonexistent=1)


def test_builders_accept_ghost_author() -> None:
    at = datetime(2024, 1, 2, tzinfo=UTC)

    assert builders.review(None, at).author is None
    assert builders.review_comment(None, "a.py", at).author is None
    assert builders.conversation_comment(None, at).author is None
