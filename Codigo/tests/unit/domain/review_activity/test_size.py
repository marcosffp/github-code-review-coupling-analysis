from revarq.domain.review_activity.size import count_changed_lines
from tests.fakes.builders import changed_file, pull_request


def test_sums_additions_and_deletions_of_all_files() -> None:
    pr = pull_request(
        files=[changed_file("a.py", additions=10, deletions=2), changed_file("b.py", 3, 5)]
    )

    assert count_changed_lines(pr) == 20


def test_pull_request_without_files_has_zero_lines() -> None:
    assert count_changed_lines(pull_request(files=[])) == 0
