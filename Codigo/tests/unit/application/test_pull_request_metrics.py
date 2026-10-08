from typing import Any

import pytest

from revarq.application.pull_request_metrics import pull_request_metrics
from revarq.domain.errors import ContractViolation
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from tests.fakes.contract_builders import delta, pull_request_record, repo, sha


def _small_case() -> list[PullRequestRecord]:
    first = pull_request_record(
        1,
        comment_count=4,
        changed_files=2,
        production_files=2,
        iteration_count=2,
        merge_time_hours=48.0,
        discussed_files=1,
        reviewer_count=2,
        changed_lines=10,
        touched_modules=("a",),
        touched_module_count=1,
        total_modules=4,
        pr_type=PullRequestType.FIX,
    )
    second = pull_request_record(
        2,
        comment_count=0,
        changed_files=4,
        production_files=4,
        iteration_count=0,
        merge_time_hours=12.0,
        discussed_files=0,
        reviewer_count=1,
        changed_lines=5,
        touched_modules=("a", "b"),
        touched_module_count=2,
        total_modules=4,
    )
    third = pull_request_record(
        3,
        comment_count=3,
        changed_files=1,
        production_files=1,
        iteration_count=3,
        merge_time_hours=72.0,
        discussed_files=1,
        reviewer_count=3,
        changed_lines=7,
        touched_modules=("a", "b", "c", "d"),
        touched_module_count=4,
        total_modules=4,
    )
    return [first, second, third]


def test_values_of_a_small_case_computed_by_hand() -> None:
    # dr = 2, 0, 3; ti = 2/2, 0/1 (dias < 1 viram 1), 3/3; ar = 1/2, 0, 1; revisores = 2, 1, 3.
    # norm(dr) = 2/3, 0, 1; norm(ti) = 1, 0, 1; norm(ar) = 1/2, 0, 1; norm(rev) = 1/2, 0, 1.
    # sar = 0,25 * (2/3 + 1 + 1/2 + 1/2) = 2/3, depois 0 e 1.
    deltas = [delta(1, delta_i=0.1, delta_relative=0.1)]

    first, second, third = pull_request_metrics(_small_case(), deltas)

    assert (first.review_density, first.iteration_rate, first.relative_coverage) == (2.0, 1.0, 0.5)
    assert first.review_activity_score == pytest.approx(2 / 3)
    assert (first.modules_ratio, first.changed_lines, first.pr_type) == (
        0.25,
        10,
        PullRequestType.FIX,
    )
    assert (second.review_density, second.iteration_rate, second.relative_coverage) == (0, 0, 0)
    assert second.review_activity_score == 0.0
    assert second.modules_ratio == 0.5
    assert (third.review_density, third.iteration_rate, third.relative_coverage) == (3.0, 1.0, 1.0)
    assert third.review_activity_score == 1.0
    assert third.modules_ratio == 1.0
    assert (first.delta_i, first.delta_relative) == (0.1, 0.1)


def test_pull_request_without_delta_has_no_delta_columns() -> None:
    deltas = [delta(1)]

    _, second, _ = pull_request_metrics(_small_case(), deltas)

    assert (second.delta_i, second.delta_relative) == (None, None)


def test_failed_delta_does_not_fill_the_columns() -> None:
    failed = DeltaRecord(
        repo_id=repo(),
        pr_id=3,
        sha_pre=sha("3"),
        sha_pos=sha("4"),
        status=CalculationStatus.FAILURE,
    )

    *_, third = pull_request_metrics(_small_case(), [failed])

    assert (third.delta_i, third.delta_relative) == (None, None)


def test_constant_columns_contribute_zero_to_the_score() -> None:
    same: dict[str, Any] = {
        "comment_count": 2,
        "changed_files": 2,
        "production_files": 2,
        "iteration_count": 1,
        "discussed_files": 1,
    }
    low = pull_request_record(1, reviewer_count=1, **same)
    high = pull_request_record(2, reviewer_count=3, **same)

    first, second = pull_request_metrics([low, high], [])

    assert first.review_activity_score == 0.0
    assert second.review_activity_score == 0.25


def test_output_is_sorted_by_repository_and_pull_request() -> None:
    prs = [
        pull_request_record(2, "b/b"),
        pull_request_record(9, "a/a"),
        pull_request_record(1, "b/b"),
    ]

    result = pull_request_metrics(prs, [])

    assert [(m.repo_id.value, m.pr_id) for m in result] == [("a__a", 9), ("b__b", 1), ("b__b", 2)]


def test_no_pull_requests_gives_no_metrics() -> None:
    assert pull_request_metrics([], []) == ()


def test_delta_of_unknown_pull_request_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match=r"o__r.*revarq-validate"):
        pull_request_metrics(_small_case(), [delta(99)])


def test_repeated_delta_key_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match=r"repeated.*revarq-validate"):
        pull_request_metrics(_small_case(), [delta(1), delta(1)])


def test_pull_request_without_modules_is_a_contract_violation() -> None:
    empty = pull_request_record(1, touched_modules=(), touched_module_count=0, total_modules=0)

    with pytest.raises(ContractViolation, match=r"total_modules.*revarq-validate"):
        pull_request_metrics([empty], [])


def test_dr_and_ar_use_production_files_as_denominator() -> None:
    record = pull_request_record(
        1, comment_count=4, changed_files=10, production_files=2, discussed_files=1
    )
    other = pull_request_record(
        2, comment_count=0, changed_files=3, production_files=3, discussed_files=0
    )

    first, _ = pull_request_metrics([record, other], [])

    assert first.review_density == 2.0
    assert first.relative_coverage == 0.5


def test_pull_requests_without_production_files_have_no_metrics() -> None:
    records = [
        *_small_case(),
        pull_request_record(9, production_files=0, discussed_files=0),
    ]

    result = pull_request_metrics(records, [])

    assert [metric.pr_id for metric in result] == [1, 2, 3]


def test_the_score_is_fitted_only_on_pull_requests_with_production_files() -> None:
    without = pull_request_record(9, comment_count=99, production_files=0, discussed_files=0)

    assert pull_request_metrics([*_small_case(), without], []) == pull_request_metrics(
        _small_case(), []
    )
