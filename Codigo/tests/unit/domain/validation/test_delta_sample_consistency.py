from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.validation.delta_sample_consistency import DeltaSampleConsistency
from tests.fakes.contract_builders import dataset, delta, pull_request_record, repository


def _sampled(count: int, full_name: str = "o/r") -> tuple[PullRequestRecord, ...]:
    return tuple(
        pull_request_record(number, full_name, in_delta_sample=True)
        for number in range(1, count + 1)
    )


def _deltas(count: int, full_name: str = "o/r") -> tuple[object, ...]:
    return tuple(delta(number, full_name) for number in range(1, count + 1))


def _result(*, rule: DeltaSampleConsistency | None = None, **fields: Any) -> list[tuple[str, str]]:
    violations = (rule or DeltaSampleConsistency()).check(dataset(**fields))
    return [(v.file, v.key) for v in violations]


def test_code() -> None:
    assert DeltaSampleConsistency.code == "delta_sample_consistency"


def test_default_expected_is_three() -> None:
    assert DeltaSampleConsistency().expected == 3


def test_consistent_sample_is_valid() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": (*_sampled(3), pull_request_record(10)),
        "deltas": _deltas(3),
    }

    assert _result(**data) == []


def test_flagged_pull_request_without_delta_row_is_reported() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": _sampled(3),
        "deltas": _deltas(2),
    }

    assert _result(**data) == [("pr_dados.csv", "o__r#3")]


def test_unflagged_pull_request_with_delta_row_is_reported() -> None:
    prs = (*_sampled(3), pull_request_record(4))
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": prs,
        "deltas": _deltas(4),
    }

    assert _result(**data) == [("pr_dados.csv", "o__r#4")]


def test_delta_row_is_matched_per_repository() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": _sampled(3),
        "deltas": _deltas(3, "a/b"),
    }

    pr_keys = [key for file, key in _result(**data) if file == "pr_dados.csv"]

    assert pr_keys == ["o__r#1", "o__r#2", "o__r#3"]


def test_starter_with_wrong_sample_size_is_reported() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": _sampled(2),
        "deltas": _deltas(2),
    }

    assert _result(**data) == [("pr_dados.csv", "o__r")]


def test_starter_with_too_many_sampled_is_reported() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": _sampled(4),
        "deltas": _deltas(4),
    }

    assert _result(**data) == [("pr_dados.csv", "o__r")]


def test_message_has_the_sample_size() -> None:
    data = dataset(repositories=(repository(),))

    assert (
        DeltaSampleConsistency().check(data)[0].message
        == "sample has 0 pull request(s), expected 3"
    )


def test_non_starters_have_no_sample_size_requirement() -> None:
    reserve = repository(status=RepositoryStatus.RESERVE)

    assert _result(repositories=(reserve,)) == []


def test_expected_is_configurable() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": _sampled(1),
        "deltas": _deltas(1),
    }

    assert _result(rule=DeltaSampleConsistency(expected=1), **data) == []
    assert _result(rule=DeltaSampleConsistency(expected=2), **data) == [("pr_dados.csv", "o__r")]


def test_all_violations_are_reported_in_deterministic_order() -> None:
    data: dict[str, Any] = {
        "repositories": (repository("o/r"), repository("a/b")),
        "pull_requests": (
            pull_request_record(9, "o/r", in_delta_sample=True),
            pull_request_record(2, "a/b", in_delta_sample=True),
            pull_request_record(1, "o/r", in_delta_sample=True),
        ),
    }

    assert _result(**data) == [
        ("pr_dados.csv", "a__b#2"),
        ("pr_dados.csv", "o__r#1"),
        ("pr_dados.csv", "o__r#9"),
        ("pr_dados.csv", "a__b"),
        ("pr_dados.csv", "o__r"),
    ]


def test_negative_expected_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="expected"):
        DeltaSampleConsistency(expected=-1)


def test_delta_rows_without_pull_request_are_reported_in_deterministic_order() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": _sampled(3),
        "deltas": (*_deltas(3), delta(9, "o/r"), delta(4, "o/r"), delta(2, "a/b")),
    }

    assert _result(**data) == [
        ("delta_pr.csv", "a__b#2"),
        ("delta_pr.csv", "o__r#4"),
        ("delta_pr.csv", "o__r#9"),
    ]


def test_orphan_delta_row_does_not_flag_pull_request_of_another_repository() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": _sampled(3),
        "deltas": (*_deltas(3), delta(1, "a/b")),
    }

    assert _result(**data) == [("delta_pr.csv", "a__b#1")]


@pytest.mark.parametrize(
    "ineligible",
    [
        {"author_is_bot": True},
        {"author_login": "ghost"},
        {"reviewer_count": 0, "had_human_review": False},
        {"production_files": 0, "discussed_files": 0},
    ],
)
def test_flagged_pull_request_must_pass_the_old_eligibility(ineligible: dict[str, Any]) -> None:
    sampled = _sampled(3)
    bad = pull_request_record(3, in_delta_sample=True, **ineligible)
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": (*sampled[:2], bad),
        "deltas": _deltas(3),
    }

    violations = DeltaSampleConsistency().check(dataset(**data))

    assert [(v.file, v.key) for v in violations] == [("pr_dados.csv", "o__r#3")]
    assert "eligib" in violations[0].message


def test_unflagged_ineligible_pull_requests_are_fine() -> None:
    data: dict[str, Any] = {
        "repositories": (repository(),),
        "pull_requests": (
            *_sampled(3),
            pull_request_record(10, author_is_bot=True),
            pull_request_record(11, had_human_review=False, reviewer_count=0),
        ),
        "deltas": _deltas(3),
    }

    assert _result(**data) == []
