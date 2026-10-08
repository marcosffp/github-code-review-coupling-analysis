"""Mapeamento dos campos ricos do PR (texto, ids, estado, detalhes de merge)."""

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.pull_request_mapping import pull_request_from_node
from revarq.domain.errors import PermanentError
from revarq.domain.models.account import Account, AccountKind
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha
from revarq.domain.rules.merge_method import MergeMethod, infer_merge_method
from revarq.domain.rules.pull_request_shape import is_stacked

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "pull_request_node_rich.json"


def _node() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return loaded


def _map(node: dict[str, Any]) -> PullRequest:
    return pull_request_from_node(JsonReader(node))


def test_pull_request_level_fields() -> None:
    pr = _map(_node())

    assert pr.id == "PR_kwDORich0001"
    assert pr.author == Account("alice")
    assert pr.author_association == "MEMBER"
    assert pr.merged_by == "carol"
    assert pr.additions == 130
    assert pr.deletions == 20
    assert pr.changed_files == 4
    assert pr.commit_count == 3
    assert pr.is_draft is False
    assert pr.truncated is False
    assert pr.merge_commit_subject == "Move the gateway into billing (#77)"
    assert pr.merge_commit_sha == Sha("1" * 40)
    assert pr.parent_sha == Sha("2" * 40)
    assert pr.parent_shas == (Sha("2" * 40),)


def test_merge_details_feed_the_merge_method_rule() -> None:
    pr = _map(_node())

    assert pr.merge_commit_subject is not None
    method = infer_merge_method(
        len(pr.parent_shas), pr.commit_count or 0, pr.merge_commit_subject, pr.number
    )
    assert method is MergeMethod.SQUASH


def test_merge_commit_with_two_parents_keeps_all_of_them() -> None:
    node = _node()
    node["mergeCommit"]["parents"] = {
        "totalCount": 2,
        "nodes": [{"oid": "2" * 40}, {"oid": "3" * 40}],
    }

    pr = _map(node)

    assert pr.parent_shas == (Sha("2" * 40), Sha("3" * 40))
    assert pr.parent_sha == Sha("2" * 40)
    assert pr.truncated is False


def test_reviews_keep_text_ids_state_and_commit() -> None:
    reviews = _map(_node()).reviews

    assert [review.id for review in reviews] == ["PRR_1", "PRR_2", "PRR_3"]
    assert [review.state for review in reviews] == [
        ReviewState.CHANGES_REQUESTED,
        ReviewState.APPROVED,
        ReviewState.COMMENTED,
    ]
    assert reviews[0].body == "The billing module must not import payments."
    assert reviews[0].commit_sha == Sha("a" * 40)
    assert reviews[0].author_association == "MEMBER"
    assert reviews[2].commit_sha is None


def test_review_without_body_has_no_text() -> None:
    approval = _map(_node()).reviews[1]

    assert approval.body == ""
    assert approval.has_text is False
    assert approval.state is ReviewState.APPROVED


def test_bot_accounts_get_the_bot_kind() -> None:
    pr = _map(_node())

    assert pr.reviews[2].author == Account("coverage-bot", kind=AccountKind.BOT)
    assert pr.reviews[2].author is not None
    assert pr.reviews[2].author.is_bot_type is True
    assert pr.conversation_comments[1].author == Account("release-bot", is_bot_type=True)


def test_resolved_thread_comments() -> None:
    first, reply = _map(_node()).review_comments[:2]

    assert first.id == "PRRC_1"
    assert first.body == "This creates a cycle with payments."
    assert first.line == 12
    assert first.thread_id == "PRRT_1"
    assert first.review_id == "PRR_1"
    assert first.in_reply_to is None
    assert first.resolved is True
    assert first.resolved_by == "carol"
    assert first.outdated is False
    assert first.author_association == "MEMBER"
    assert reply.in_reply_to == "PRRC_1"
    assert reply.resolved is True
    assert reply.path == "src/billing/gateway.py"


def test_outdated_unresolved_thread_by_a_deleted_account() -> None:
    comment = _map(_node()).review_comments[2]

    assert comment.author is None
    assert comment.outdated is True
    assert comment.resolved is False
    assert comment.resolved_by is None
    assert comment.line is None
    assert comment.review_id is None
    assert comment.thread_id == "PRRT_2"


def test_conversation_comments_keep_text_and_ids() -> None:
    comments = _map(_node()).conversation_comments

    assert [comment.id for comment in comments] == ["IC_1", "IC_2"]
    assert comments[0].body == "Ready for review."
    assert comments[0].author_association == "MEMBER"


def test_commits_keep_author_login_when_there_is_one() -> None:
    commits = _map(_node()).commits

    assert [commit.author_login for commit in commits] == ["alice", None, None]


def test_files_keep_status_and_cannot_know_previous_path() -> None:
    files = _map(_node()).files

    assert [file.status for file in files] == [
        FileStatus.RENAMED,
        FileStatus.MODIFIED,
        FileStatus.REMOVED,
        FileStatus.ADDED,
    ]
    assert all(file.previous_path is None for file in files)


def test_unknown_change_type_is_a_permanent_error() -> None:
    node = _node()
    node["files"]["nodes"][0]["changeType"] = "TELEPORTED"

    with pytest.raises(PermanentError, match="changeType"):
        _map(node)


def test_unknown_review_state_is_a_permanent_error() -> None:
    node = _node()
    node["reviews"]["nodes"][0]["state"] = "MAYBE"

    with pytest.raises(PermanentError, match="state"):
        _map(node)


def test_ghost_pull_request_author_stays_none() -> None:
    node = _node()
    node["author"] = None
    node["authorAssociation"] = "NONE"
    node["mergedBy"] = None

    pr = _map(node)

    assert pr.author is None
    assert pr.merged_by is None


def test_account_kinds_from_typename() -> None:
    node = _node()
    for typename, kind in (
        ("User", AccountKind.USER),
        ("Bot", AccountKind.BOT),
        ("Organization", AccountKind.ORGANIZATION),
        ("Mannequin", AccountKind.UNKNOWN),
    ):
        node["author"] = {"__typename": typename, "login": "x"}
        author = _map(node).author
        assert author is not None
        assert author.kind is kind


def test_draft_that_became_ready_uses_the_ready_event() -> None:
    node = _node()
    node["isDraft"] = False
    node["readyForReviewEvents"] = {"nodes": [{"createdAt": "2025-03-02T08:00:00Z"}]}

    pr = _map(node)

    assert pr.ready_for_review_at == datetime(2025, 3, 2, 8, 0, tzinfo=UTC)
    assert pr.is_draft is False


def test_never_draft_uses_created_at() -> None:
    assert _map(_node()).ready_for_review_at == datetime(2025, 3, 1, 9, 0, tzinfo=UTC)


def test_ready_again_after_a_conversion_to_draft_keeps_created_at() -> None:
    node = _node()
    node["convertToDraftEvents"] = {"nodes": [{"createdAt": "2025-03-01T10:00:00Z"}]}
    node["readyForReviewEvents"] = {"nodes": [{"createdAt": "2025-03-02T08:00:00Z"}]}

    assert _map(node).ready_for_review_at == datetime(2025, 3, 1, 9, 0, tzinfo=UTC)


def test_still_a_draft_has_no_ready_instant_other_than_created_at() -> None:
    node = _node()
    node["isDraft"] = True
    node["mergedAt"] = None
    node["mergeCommit"] = None

    pr = _map(node)

    assert pr.is_draft is True
    assert pr.ready_for_review_at is None


def test_converted_to_draft_after_being_ready_keeps_created_at() -> None:
    node = _node()
    node["isDraft"] = True
    node["mergedAt"] = None
    node["mergeCommit"] = None
    node["convertToDraftEvents"] = {"nodes": [{"createdAt": "2025-03-01T10:00:00Z"}]}

    assert _map(node).ready_for_review_at == datetime(2025, 3, 1, 9, 0, tzinfo=UTC)


def test_a_node_without_the_draft_fields_has_no_ready_instant() -> None:
    node = _node()
    for key in ("isDraft", "readyForReviewEvents", "convertToDraftEvents"):
        del node[key]

    pr = _map(node)

    assert pr.ready_for_review_at is None
    assert pr.is_draft is False


def test_stacked_pull_request() -> None:
    node = _node()
    node["baseRefName"] = "feature/parent"

    pr = _map(node)

    assert is_stacked(pr.base_branch, "main") is True


@pytest.mark.parametrize(
    "mutate",
    [
        lambda n: n["files"].update(pageInfo={"hasNextPage": True, "endCursor": "x"}),
        lambda n: n["reviews"].update(pageInfo={"hasNextPage": True, "endCursor": "x"}),
        lambda n: n["reviewThreads"]["nodes"][0]["comments"].update(
            pageInfo={"hasNextPage": True, "endCursor": "x"}
        ),
        lambda n: n["commits"].update(totalCount=300),
        lambda n: n.update(changedFiles=3001),
        lambda n: n["mergeCommit"]["parents"].update(totalCount=101),
    ],
    ids=["files", "reviews", "thread-comments", "commit-cap", "file-cap", "parents"],
)
def test_incomplete_connections_mark_the_pull_request_as_truncated(mutate: Any) -> None:
    node = copy.deepcopy(_node())
    mutate(node)

    assert _map(node).truncated is True


def test_a_complete_pull_request_is_not_truncated() -> None:
    assert _map(_node()).truncated is False
