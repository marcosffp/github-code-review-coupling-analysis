from datetime import timedelta

from revarq.domain.models.window_index import WindowIndex
from revarq.domain.validation.window_matches_releases import WindowMatchesReleases
from tests.fakes.contract_builders import (
    dataset,
    pull_request_record,
    release_date,
    releases,
)


def _check(*pull_requests: object, release_count: int = 6, full_name: str = "o/r") -> list[str]:
    data = dataset(
        releases=releases(release_count, full_name),
        pull_requests=tuple(pull_requests),
    )
    return [f"{v.file}|{v.key}" for v in WindowMatchesReleases().check(data)]


def test_code() -> None:
    assert WindowMatchesReleases.code == "window_matches_releases"


def test_valid_dataset_has_no_violation() -> None:
    assert _check(pull_request_record(1)) == []


def test_window_closing_release_date_is_inclusive() -> None:
    pr = pull_request_record(1, merged_at=release_date(1), window=WindowIndex(1))

    assert _check(pr) == []


def test_wrong_window_is_reported_with_file_and_key() -> None:
    pr = pull_request_record(7, window=WindowIndex(2))

    assert _check(pr) == ["pr_dados.csv|o__r#7"]


def test_pull_request_merged_outside_any_window_is_reported() -> None:
    before = pull_request_record(
        1, created_at=release_date(0) - timedelta(days=5), merged_at=release_date(0)
    )
    after = pull_request_record(
        2,
        created_at=release_date(5) + timedelta(days=1),
        merged_at=release_date(5) + timedelta(days=2),
    )

    assert _check(before, after) == ["pr_dados.csv|o__r#1", "pr_dados.csv|o__r#2"]


def test_every_violation_is_reported_in_deterministic_order() -> None:
    bad_high = pull_request_record(9, window=WindowIndex(3))
    bad_low = pull_request_record(2, window=WindowIndex(4))
    other_repo = pull_request_record(1, full_name="a/b", window=WindowIndex(4))
    data = dataset(
        releases=releases(6) + releases(6, "a/b"),
        pull_requests=(bad_high, other_repo, bad_low),
    )

    keys = [v.key for v in WindowMatchesReleases().check(data)]

    assert keys == ["a__b#1", "o__r#2", "o__r#9"]


def test_repository_without_usable_releases_is_reported_once() -> None:
    first = pull_request_record(1)
    second = pull_request_record(2)

    assert _check(first, second, release_count=1) == ["releases.csv|o__r"]


def test_pull_request_of_repository_without_releases_is_reported() -> None:
    data = dataset(pull_requests=(pull_request_record(1),))

    violations = WindowMatchesReleases().check(data)

    assert [(v.file, v.key) for v in violations] == [("releases.csv", "o__r")]


def test_releases_of_other_repositories_are_ignored() -> None:
    pr = pull_request_record(1, window=WindowIndex(2))
    data = dataset(releases=releases(6, "a/b"), pull_requests=(pr,))

    assert [v.file for v in WindowMatchesReleases().check(data)] == ["releases.csv"]
