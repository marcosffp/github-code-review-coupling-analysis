import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.validation.minimum_pull_requests import MinimumPullRequests
from tests.fakes.contract_builders import dataset, pull_request_record, repo, repository


def _prs(count: int, full_name: str = "o/r") -> tuple[object, ...]:
    return tuple(pull_request_record(number, full_name) for number in range(1, count + 1))


def _result(rule: MinimumPullRequests, **fields: object) -> list[tuple[str, str]]:
    return [(v.file, v.key) for v in rule.check(dataset(**fields))]


def test_code() -> None:
    assert MinimumPullRequests.code == "minimum_pull_requests"


def test_default_minimum_is_twenty() -> None:
    assert MinimumPullRequests().minimum == 20


def test_starter_with_enough_pull_requests_is_valid() -> None:
    data = {"repositories": (repository(),), "pull_requests": _prs(20)}

    assert _result(MinimumPullRequests(), **data) == []


def test_starter_below_minimum_is_reported_with_file_and_key() -> None:
    data = {"repositories": (repository(),), "pull_requests": _prs(19)}

    assert _result(MinimumPullRequests(), **data) == [("pr_dados.csv", "o__r")]


def test_starter_without_pull_requests_is_reported() -> None:
    assert _result(MinimumPullRequests(), repositories=(repository(),)) == [
        ("pr_dados.csv", "o__r")
    ]


def test_message_has_the_count_and_the_minimum() -> None:
    data = dataset(repositories=(repository(),), pull_requests=_prs(3))

    assert (
        MinimumPullRequests(5).check(data)[0].message
        == "repository has 3 pull request(s), minimum is 5"
    )


def test_justified_short_repository_is_exempt() -> None:
    data = {
        "repositories": (repository(),),
        "pull_requests": _prs(2),
        "justified_short_repos": frozenset({repo()}),
    }

    assert _result(MinimumPullRequests(), **data) == []


def test_justification_of_another_repository_does_not_exempt() -> None:
    data = {
        "repositories": (repository(),),
        "justified_short_repos": frozenset({repo("a/b")}),
    }

    assert _result(MinimumPullRequests(), **data) == [("pr_dados.csv", "o__r")]


@pytest.mark.parametrize("status", [RepositoryStatus.RESERVE, RepositoryStatus.REJECTED])
def test_non_starters_are_ignored(status: RepositoryStatus) -> None:
    assert _result(MinimumPullRequests(), repositories=(repository(status=status),)) == []


def test_every_short_starter_is_reported_in_deterministic_order() -> None:
    data = {
        "repositories": (repository("o/r"), repository("a/b"), repository("c/d")),
        "pull_requests": _prs(25, "c/d") + _prs(1, "o/r"),
    }

    assert [key for _, key in _result(MinimumPullRequests(), **data)] == ["a__b", "o__r"]


def test_count_is_per_repository() -> None:
    data = {
        "repositories": (repository("o/r"),),
        "pull_requests": _prs(10, "o/r") + _prs(10, "a/b"),
    }

    assert _result(MinimumPullRequests(), **data) == [("pr_dados.csv", "o__r")]


def test_negative_minimum_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="minimum"):
        MinimumPullRequests(-1)


def test_zero_minimum_accepts_everything() -> None:
    assert _result(MinimumPullRequests(0), repositories=(repository(),)) == []
