from datetime import UTC, datetime, timedelta

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.tag import Tag
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy

_REPO = RepoId("psf", "requests")
_DAY0 = datetime(2024, 1, 1, tzinfo=UTC)


def _tag(name: str, day: int, sha_char: str | None = None) -> Tag:
    char = sha_char or format(day % 16, "x")
    return Tag(name, Sha(char * 40), _DAY0 + timedelta(days=day))


def _selector(count: int) -> ReleaseSelector:
    return ReleaseSelector(StableTagPolicy(), count)


def test_only_stable_tags_are_selected() -> None:
    tags = [_tag("v1.0.0", 1), _tag("v1.1.0-rc1", 2), _tag("v1.1.0", 3)]

    releases = _selector(6).select(_REPO, tags)

    assert [release.tag for release in releases] == ["v1.0.0", "v1.1.0"]


def test_releases_are_chronological_with_indices_from_oldest() -> None:
    tags = [_tag("v3", 30), _tag("v1", 10), _tag("v2", 20)]

    releases = _selector(6).select(_REPO, tags)

    assert [(r.release_index.label, r.tag) for r in releases] == [
        ("R0", "v1"),
        ("R1", "v2"),
        ("R2", "v3"),
    ]
    assert releases[0].repo_id == _REPO
    assert releases[0].release_date == _DAY0 + timedelta(days=10)
    assert releases[0].commit_sha == Sha("a" * 40)


def test_tags_on_the_same_commit_keep_the_greatest_name() -> None:
    tags = [_tag("v1.0", 1, "a"), _tag("v1.0.0", 1, "a"), _tag("v2.0", 2, "b")]

    releases = _selector(6).select(_REPO, tags)

    assert [release.tag for release in releases] == ["v1.0.0", "v2.0"]


def test_same_commit_choice_is_version_aware() -> None:
    tags = [_tag("v1.9.0", 1, "a"), _tag("v1.10.0", 1, "a")]

    releases = _selector(6).select(_REPO, tags)

    assert [release.tag for release in releases] == ["v1.10.0"]


def test_equal_date_tie_break_is_version_aware() -> None:
    tags = [_tag("v1.10.0", 5, "b"), _tag("v1.9.0", 5, "a")]

    releases = _selector(6).select(_REPO, tags)

    assert [release.tag for release in releases] == ["v1.9.0", "v1.10.0"]


def test_keeps_only_the_most_recent_count() -> None:
    tags = [_tag(f"v{n}", n) for n in range(1, 9)]

    releases = _selector(6).select(_REPO, tags)

    assert [release.tag for release in releases] == [f"v{n}" for n in range(3, 9)]
    assert [release.release_index.position for release in releases] == list(range(6))


def test_returns_what_exists_when_there_are_few() -> None:
    releases = _selector(6).select(_REPO, [_tag("v1", 1), _tag("v2", 2)])

    assert len(releases) == 2


def test_no_tags_gives_no_releases() -> None:
    assert _selector(6).select(_REPO, []) == ()


def test_same_date_is_ordered_by_name() -> None:
    tags = [_tag("v2", 5, "b"), _tag("v1", 5, "a")]

    releases = _selector(6).select(_REPO, tags)

    assert [release.tag for release in releases] == ["v1", "v2"]


@pytest.mark.parametrize("count", [0, -1])
def test_non_positive_count_is_rejected(count: int) -> None:
    with pytest.raises(ContractViolation, match="count"):
        _selector(count)
