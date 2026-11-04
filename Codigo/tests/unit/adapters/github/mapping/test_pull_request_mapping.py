import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.pull_request_mapping import pull_request_from_node
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.pull_request_commit import PullRequestCommit
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "pull_request_node.json"


def _node() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return loaded


def _thread(path: object, comment_path: object) -> dict[str, object]:
    comment = {
        "author": {"__typename": "User", "login": "bob"},
        "createdAt": "2025-03-02T09:30:00Z",
        "path": comment_path,
    }
    return {"path": path, "comments": {"nodes": [comment]}}


def test_maps_the_full_fixture() -> None:
    pr = pull_request_from_node(JsonReader(_node()))

    assert pr.number == 42
    assert pr.title == "Extract payment gateway"
    assert pr.author == Account("alice")
    assert pr.created_at == datetime(2025, 3, 1, 9, 0, tzinfo=UTC)
    assert pr.merged_at == datetime(2025, 3, 3, 15, 30, tzinfo=UTC)
    assert pr.base_branch == "main"
    assert pr.merge_commit_sha == Sha("1" * 40)
    assert pr.parent_sha == Sha("2" * 40)
    assert pr.labels == ("refactor",)
    assert pr.reviews == (
        Review(
            Account("bob"),
            datetime(2025, 3, 2, 10, 0, tzinfo=UTC),
            "Looks good",
            state=ReviewState.APPROVED,
        ),
    )
    assert pr.review_comments == (
        ReviewComment(
            Account("bob"),
            "src/pay/gateway.py",
            datetime(2025, 3, 2, 9, 30, tzinfo=UTC),
            resolved=True,
        ),
        ReviewComment(
            Account("alice"),
            "src/pay/gateway.py",
            datetime(2025, 3, 2, 9, 45, tzinfo=UTC),
            resolved=True,
        ),
    )
    assert pr.conversation_comments == (
        ConversationComment(
            Account("alice"), datetime(2025, 3, 1, 12, 0, tzinfo=UTC), body="Ready for review"
        ),
    )
    assert pr.commits == (
        PullRequestCommit(Sha("a" * 40), datetime(2025, 2, 28, 18, 0, tzinfo=UTC)),
        PullRequestCommit(Sha("b" * 40), datetime(2025, 3, 1, 8, 0, tzinfo=UTC)),
    )
    assert pr.files == (
        ChangedFile("src/pay/gateway.py", 120, 15),
        ChangedFile("README.md", 3, 0),
    )


def test_pending_review_is_ignored() -> None:
    pr = pull_request_from_node(JsonReader(_node()))

    assert [review.author for review in pr.reviews] == [Account("bob")]


def test_bot_author() -> None:
    node = {**_node(), "author": {"__typename": "Bot", "login": "dependabot"}}

    pr = pull_request_from_node(JsonReader(node))

    assert pr.author == Account("dependabot", is_bot_type=True)


def test_ghost_author_and_ghost_review_author() -> None:
    reviews = {"nodes": [{"author": None, "submittedAt": "2025-03-02T10:00:00Z", "body": "x"}]}
    node = {**_node(), "author": None, "reviews": reviews}

    pr = pull_request_from_node(JsonReader(node))

    assert pr.author is None
    assert pr.reviews[0].author is None


def test_thread_path_is_used_for_its_comments() -> None:
    threads = {"nodes": [_thread("src/a.py", "src/other.py")]}
    node = {**_node(), "reviewThreads": threads}

    pr = pull_request_from_node(JsonReader(node))

    assert [comment.path for comment in pr.review_comments] == ["src/a.py"]


def test_null_thread_path_falls_back_to_comment_path() -> None:
    threads = {"nodes": [_thread(None, "src/other.py")]}
    node = {**_node(), "reviewThreads": threads}

    pr = pull_request_from_node(JsonReader(node))

    assert [comment.path for comment in pr.review_comments] == ["src/other.py"]


def test_null_merge_commit() -> None:
    node = {**_node(), "mergeCommit": None, "mergedAt": None}

    pr = pull_request_from_node(JsonReader(node))

    assert pr.merge_commit_sha is None
    assert pr.parent_sha is None
    assert pr.merged_at is None


def test_merge_commit_without_parents() -> None:
    node = {**_node(), "mergeCommit": {"oid": "1" * 40, "parents": {"nodes": []}}}

    pr = pull_request_from_node(JsonReader(node))

    assert pr.merge_commit_sha == Sha("1" * 40)
    assert pr.parent_sha is None


def test_merged_before_created_is_contract_violation() -> None:
    node = {**_node(), "mergedAt": "2025-02-01T00:00:00Z"}

    with pytest.raises(ContractViolation, match="merged_at"):
        pull_request_from_node(JsonReader(node))


def test_invalid_sha_is_contract_violation() -> None:
    node = {**_node(), "mergeCommit": {"oid": "xyz", "parents": {"nodes": []}}}

    with pytest.raises(ContractViolation):
        pull_request_from_node(JsonReader(node))


@pytest.mark.parametrize(
    "connection", ["files", "labels", "reviews", "reviewThreads", "comments", "commits"]
)
def test_null_connection_is_permanent_error_naming_it(connection: str) -> None:
    node = {**_node(), connection: None}

    with pytest.raises(PermanentError, match=rf"^\$\.{connection}: connection is null"):
        pull_request_from_node(JsonReader(node))


def test_null_thread_comments_connection_is_permanent_error() -> None:
    thread = {"path": "src/a.py", "comments": None}
    node = {**_node(), "reviewThreads": {"nodes": [thread]}}
    expected = r"reviewThreads\.nodes\[0\]\.comments: connection is null"

    with pytest.raises(PermanentError, match=expected):
        pull_request_from_node(JsonReader(node))


def test_malformed_field_is_permanent_error_with_path() -> None:
    node = {**_node(), "files": {"nodes": [{"path": "a", "additions": "many", "deletions": 0}]}}

    with pytest.raises(PermanentError, match=r"files\.nodes\[0\]\.additions"):
        pull_request_from_node(JsonReader(node))


def test_path_listed_as_deleted_and_added_is_one_type_change() -> None:
    nodes = [
        {"path": "a", "additions": 0, "deletions": 22, "changeType": "DELETED"},
        {"path": "b", "additions": 3, "deletions": 1, "changeType": "MODIFIED"},
        {"path": "a", "additions": 1, "deletions": 0, "changeType": "ADDED"},
    ]
    pr = pull_request_from_node(JsonReader({**_node(), "files": {"nodes": nodes}}))

    assert [(f.path, f.additions, f.deletions, f.status) for f in pr.files] == [
        ("a", 1, 22, FileStatus.CHANGED),
        ("b", 3, 1, FileStatus.MODIFIED),
    ]
