import pytest

from revarq.application.roster import RepositoryRoster
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus


def _record(
    name: str,
    status: RepositoryStatus = RepositoryStatus.STARTER,
    language: Language = Language.PYTHON,
) -> RepositoryRecord:
    return RepositoryRecord(RepoId("octo", name), Member.P1, language, status)


def _roster() -> RepositoryRoster:
    return RepositoryRoster(
        [
            _record("charlie", RepositoryStatus.RESERVE),
            _record("bravo", RepositoryStatus.REJECTED),
            _record("delta", RepositoryStatus.STARTER, Language.JAVA),
            _record("alpha"),
            _record("echo", RepositoryStatus.EXTRACTOR_FAILURE),
        ]
    )


def test_starters_are_sorted_and_exclude_other_statuses() -> None:
    names = [record.repo_id.name for record in _roster().starters()]

    assert names == ["alpha", "delta"]


def test_accepted_includes_starters_and_reserves_sorted() -> None:
    names = [record.repo_id.name for record in _roster().accepted()]

    assert names == ["alpha", "charlie", "delta"]


def test_language_of_known_repository() -> None:
    assert _roster().language_of(RepoId("octo", "delta")) is Language.JAVA


def test_get_returns_the_record() -> None:
    assert _roster().get(RepoId("octo", "bravo")).status is RepositoryStatus.REJECTED


def test_get_missing_repository_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="octo__zulu"):
        _roster().get(RepoId("octo", "zulu"))


def test_language_of_missing_repository_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="octo__zulu"):
        _roster().language_of(RepoId("octo", "zulu"))


def test_duplicate_repository_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="octo__alpha"):
        RepositoryRoster([_record("alpha"), _record("alpha", RepositoryStatus.RESERVE)])


def test_empty_roster_has_no_repositories() -> None:
    roster = RepositoryRoster([])

    assert roster.starters() == ()
    assert roster.accepted() == ()
