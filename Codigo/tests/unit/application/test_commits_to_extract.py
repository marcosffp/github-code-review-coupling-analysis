from revarq.application.commits_to_extract import commits_to_extract
from revarq.domain.models.pull_request_record import PullRequestRecord
from tests.fakes.contract_builders import pull_request_record, release, sha


def _pull_request(pr_id: int, parent: str, merge: str, sampled: bool = True) -> PullRequestRecord:
    return pull_request_record(
        pr_id, parent_sha=sha(parent), merge_commit_sha=sha(merge), in_delta_sample=sampled
    )


def test_joins_release_commits_with_pull_request_parents_and_merges() -> None:
    releases = (release(0, commit_char="a"), release(1, commit_char="b"))

    result = commits_to_extract(releases, (_pull_request(1, "c", "d"),))

    assert result == (sha("a"), sha("b"), sha("c"), sha("d"))


def test_ignores_pull_requests_outside_the_delta_sample() -> None:
    result = commits_to_extract(
        (release(0, commit_char="a"),), (_pull_request(1, "c", "d", sampled=False),)
    )

    assert result == (sha("a"),)


def test_has_no_duplicates() -> None:
    releases = (release(0, commit_char="a"), release(1, commit_char="a"))
    prs = (_pull_request(1, "a", "c"), _pull_request(2, "c", "c"))

    assert commits_to_extract(releases, prs) == (sha("a"), sha("c"))


def test_orders_releases_by_index_then_pull_requests_by_number() -> None:
    releases = (release(1, commit_char="b"), release(0, commit_char="a"))
    prs = (_pull_request(9, "f", "e"), _pull_request(2, "d", "c"))

    result = commits_to_extract(releases, prs)

    assert result == (sha("a"), sha("b"), sha("d"), sha("c"), sha("f"), sha("e"))
