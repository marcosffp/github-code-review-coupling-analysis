from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from revarq.application.release_lookup import ReleaseLookup
from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex

_A = RepoId("octo", "alpha")
_B = RepoId("octo", "beta")


def _release(repo: RepoId, position: int) -> ReleaseRecord:
    return ReleaseRecord(
        repo_id=repo,
        release_index=ReleaseIndex(position),
        tag=f"v{position}",
        commit_sha=Sha(f"{position:x}" * 40),
        release_date=datetime(2024, 1, 1 + position, tzinfo=UTC),
    )


def _lookup() -> ReleaseLookup:
    return ReleaseLookup([_release(_A, 2), _release(_A, 0), _release(_B, 0), _release(_A, 1)])


def test_of_returns_the_repository_releases_sorted_by_index() -> None:
    positions = [release.release_index.position for release in _lookup().of(_A)]

    assert positions == [0, 1, 2]


def test_of_ignores_other_repositories() -> None:
    assert len(_lookup().of(_B)) == 1


def test_of_unknown_repository_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="octo__zulu"):
        _lookup().of(RepoId("octo", "zulu"))


def test_assigner_uses_the_repository_releases() -> None:
    assigner = _lookup().assigner(_A)

    assert assigner.windows == (WindowIndex(1), WindowIndex(2))


def test_assigner_with_a_single_release_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        _lookup().assigner(_B)


def test_at_returns_the_release_of_the_index() -> None:
    assert _lookup().at(_A, ReleaseIndex(1)).tag == "v1"


def test_at_missing_index_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="R5"):
        _lookup().at(_A, ReleaseIndex(5))


def test_at_unknown_repository_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="octo__zulu"):
        _lookup().at(RepoId("octo", "zulu"), ReleaseIndex(0))


def test_sha_set_collects_the_commit_shas() -> None:
    assert _lookup().sha_set(_A) == frozenset({Sha("0" * 40), Sha("1" * 40), Sha("2" * 40)})


def _lookup_with_duplicate() -> ReleaseLookup:
    return ReleaseLookup([_release(_A, 0), _release(_A, 0), _release(_B, 0)])


def test_duplicate_release_index_fails_only_that_repository() -> None:
    lookup = _lookup_with_duplicate()

    assert len(lookup.of(_B)) == 1
    with pytest.raises(ContractViolation, match="R0"):
        lookup.of(_A)


@pytest.mark.parametrize("operation", ["at", "assigner", "sha_set"])
def test_duplicate_release_index_fails_every_access(operation: str) -> None:
    lookup = _lookup_with_duplicate()
    calls: dict[str, Callable[[], object]] = {
        "at": lambda: lookup.at(_A, ReleaseIndex(0)),
        "assigner": lambda: lookup.assigner(_A),
        "sha_set": lambda: lookup.sha_set(_A),
    }

    with pytest.raises(ContractViolation, match="R0"):
        calls[operation]()


def test_nearest_is_r0_up_to_its_date_and_the_last_release_after_it() -> None:
    lookup = _lookup()
    first = _release(_A, 0).release_date

    assert lookup.nearest(_A, first - timedelta(days=30)).release_index == ReleaseIndex(0)
    assert lookup.nearest(_A, first).release_index == ReleaseIndex(0)
    assert lookup.nearest(_A, first + timedelta(seconds=1)).release_index == ReleaseIndex(2)
    assert lookup.nearest(_A, first + timedelta(days=400)).release_index == ReleaseIndex(2)


def test_nearest_of_an_unknown_repository_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        _lookup().nearest(RepoId("octo", "gamma"), datetime(2024, 1, 1, tzinfo=UTC))
