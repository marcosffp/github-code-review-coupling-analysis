import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.validation.starter_has_all_releases import StarterHasAllReleases
from tests.fakes.contract_builders import coupling, dataset, release, releases, repository, sha


def _couplings(count: int = 6, full_name: str = "o/r") -> tuple[CouplingRecord, ...]:
    return tuple(coupling(position, full_name) for position in range(count))


def _result(rule: StarterHasAllReleases | None = None, **fields: object) -> list[tuple[str, str]]:
    violations = (rule or StarterHasAllReleases()).check(dataset(**fields))
    return [(v.file, v.key) for v in violations]


def test_code() -> None:
    assert StarterHasAllReleases.code == "starter_has_all_releases"


def test_complete_starter_is_valid() -> None:
    assert _result(repositories=(repository(),), releases=releases(), couplings=_couplings()) == []


def test_missing_release_is_reported_with_file_and_key() -> None:
    kept = tuple(r for r in releases() if r.release_index.position != 3)

    result = _result(repositories=(repository(),), releases=kept, couplings=_couplings())

    assert ("releases.csv", "o__r:R3") in result
    assert result == [("releases.csv", "o__r:R3"), ("acoplamento.csv", "o__r:R3")]


def test_missing_coupling_index_is_reported() -> None:
    kept = tuple(c for c in _couplings() if c.release_index.position != 5)

    result = _result(repositories=(repository(),), releases=releases(), couplings=kept)

    assert result == [("acoplamento.csv", "o__r:R5")]


def test_coupling_index_without_release_is_reported() -> None:
    result = _result(
        repositories=(repository(),),
        releases=releases(),
        couplings=(*_couplings(), coupling(7)),
    )

    assert result == [("acoplamento.csv", "o__r:R7")]


def test_repository_without_any_data_reports_every_index() -> None:
    result = _result(repositories=(repository(),))

    assert len(result) == 12


def test_all_missing_indexes_are_reported_in_deterministic_order() -> None:
    result = _result(
        StarterHasAllReleases(expected_releases=3),
        repositories=(repository("o/r"), repository("a/b")),
        releases=(release(1, "o/r"),),
        couplings=(),
    )

    assert [key for file, key in result if file == "releases.csv"] == [
        "a__b:R0",
        "a__b:R1",
        "a__b:R2",
        "o__r:R0",
        "o__r:R2",
    ]


@pytest.mark.parametrize("status", [RepositoryStatus.RESERVE, RepositoryStatus.REJECTED])
def test_non_starter_repositories_are_ignored(status: RepositoryStatus) -> None:
    assert _result(repositories=(repository(status=status),)) == []


def test_expected_releases_is_configurable() -> None:
    rule = StarterHasAllReleases(expected_releases=2)

    data = {
        "repositories": (repository(),),
        "releases": releases(2),
        "couplings": _couplings(2),
    }

    assert _result(rule, **data) == []
    assert _result(rule, **{**data, "releases": releases(1)}) == [
        ("releases.csv", "o__r:R1"),
        ("acoplamento.csv", "o__r:R1"),
    ]


def test_default_expects_six_releases() -> None:
    assert StarterHasAllReleases().expected_releases == 6


@pytest.mark.parametrize("expected", [0, -1])
def test_non_positive_expected_releases_is_rejected(expected: int) -> None:
    with pytest.raises(ContractViolation, match="expected_releases"):
        StarterHasAllReleases(expected_releases=expected)


def test_extra_release_and_coupling_indexes_are_reported() -> None:
    result = _result(
        repositories=(repository(),),
        releases=releases(8),
        couplings=_couplings(8),
    )

    assert result == [
        ("releases.csv", "o__r:R6"),
        ("releases.csv", "o__r:R7"),
        ("acoplamento.csv", "o__r:R6"),
        ("acoplamento.csv", "o__r:R7"),
    ]


def test_extra_indexes_follow_expected_releases() -> None:
    result = _result(
        StarterHasAllReleases(expected_releases=2),
        repositories=(repository(),),
        releases=releases(3),
        couplings=_couplings(2),
    )

    assert result == [("releases.csv", "o__r:R2")]


def test_coupling_commit_different_from_release_commit_is_reported_once_per_index() -> None:
    bad = (
        coupling(2, commit_sha=sha("9")),
        coupling(2, commit_sha=sha("8"), module="other"),
    )
    kept = tuple(c for c in _couplings() if c.release_index.position != 2)

    result = _result(repositories=(repository(),), releases=releases(), couplings=(*kept, *bad))

    assert result == [("acoplamento.csv", "o__r:R2")]
