from datetime import UTC, datetime

from revarq.domain.review_activity.discussed_files import count_discussed_files
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import changed_file, pull_request, review_comment

_AT = datetime(2024, 1, 2, tzinfo=UTC)
_BOTS = BotDetector()


def test_two_comments_on_the_same_file_count_once() -> None:
    pr = pull_request(
        files=[changed_file("a.py"), changed_file("b.py")],
        review_comments=[review_comment("bob", "a.py", _AT), review_comment("carol", "a.py", _AT)],
    )

    assert count_discussed_files(pr, _BOTS) == 1


def test_distinct_files_are_counted() -> None:
    pr = pull_request(
        files=[changed_file("a.py"), changed_file("b.py")],
        review_comments=[review_comment("bob", "a.py", _AT), review_comment("bob", "b.py", _AT)],
    )

    assert count_discussed_files(pr, _BOTS) == 2


def test_bot_comment_is_ignored() -> None:
    pr = pull_request(
        files=[changed_file("a.py")],
        review_comments=[review_comment("ci[bot]", "a.py", _AT)],
    )

    assert count_discussed_files(pr, _BOTS) == 0


def test_ghost_comment_is_ignored() -> None:
    pr = pull_request(
        files=[changed_file("a.py")],
        review_comments=[review_comment(None, "a.py", _AT)],
    )

    assert count_discussed_files(pr, _BOTS) == 0


def test_path_outside_changed_files_is_ignored() -> None:
    pr = pull_request(
        files=[changed_file("a.py")],
        review_comments=[review_comment("bob", "gone.py", _AT)],
    )

    assert count_discussed_files(pr, _BOTS) == 0


def test_result_never_exceeds_number_of_files() -> None:
    pr = pull_request(
        files=[changed_file("a.py")],
        review_comments=[
            review_comment("bob", "a.py", _AT),
            review_comment("bob", "other.py", _AT),
            review_comment("bob", "more.py", _AT),
        ],
    )

    assert count_discussed_files(pr, _BOTS) <= len(pr.files)


def test_author_own_inline_comment_is_ignored() -> None:
    pr = pull_request(
        files=[changed_file("a.py")],
        review_comments=[review_comment("alice", "a.py", _AT)],
    )

    assert count_discussed_files(pr, _BOTS) == 0


def test_author_exclusion_ignores_case() -> None:
    pr = pull_request(
        files=[changed_file("a.py"), changed_file("b.py")],
        review_comments=[review_comment("ALICE", "a.py", _AT), review_comment("bob", "b.py", _AT)],
    )

    assert count_discussed_files(pr, _BOTS) == 1
