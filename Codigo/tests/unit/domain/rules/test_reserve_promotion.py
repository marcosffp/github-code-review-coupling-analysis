import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.rules.reserve_promotion import promote_next_reserve

_STARTER = RepositoryStatus.STARTER
_RESERVE = RepositoryStatus.RESERVE


def _record(name: str, status: RepositoryStatus, member: Member = Member.P1) -> RepositoryRecord:
    return RepositoryRecord(RepoId("acme", name), member, Language.PYTHON, status)


def _statuses(records: tuple[RepositoryRecord, ...]) -> dict[str, RepositoryStatus]:
    return {record.repo_id.name: record.status for record in records}


def test_promotes_the_first_reserve_in_file_order() -> None:
    records = [
        _record("failed", RepositoryStatus.REJECTED),
        _record("second", _RESERVE),
        _record("first", _RESERVE),
    ]

    result = promote_next_reserve(records, RepoId("acme", "failed"))

    assert _statuses(result) == {
        "failed": RepositoryStatus.REJECTED,
        "second": _STARTER,
        "first": _RESERVE,
    }


def test_without_a_reserve_nothing_changes() -> None:
    records = [_record("failed", RepositoryStatus.REJECTED), _record("other", _STARTER)]

    assert promote_next_reserve(records, RepoId("acme", "failed")) == tuple(records)


def test_reserve_of_another_member_is_not_used() -> None:
    records = [
        _record("failed", RepositoryStatus.EXTRACTOR_FAILURE, Member.P1),
        _record("theirs", _RESERVE, Member.P2),
        _record("mine", _RESERVE, Member.P1),
    ]

    result = promote_next_reserve(records, RepoId("acme", "failed"))

    assert _statuses(result)["theirs"] is _RESERVE
    assert _statuses(result)["mine"] is _STARTER


def test_unknown_failed_repository_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="ghost"):
        promote_next_reserve([_record("a", _RESERVE)], RepoId("acme", "ghost"))
