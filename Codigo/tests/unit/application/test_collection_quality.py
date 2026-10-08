from dataclasses import replace

from revarq.application.collection_quality import check_collection_quality
from revarq.domain.models.collection_qc_record import CollectionQcRecord
from tests.fakes.contract_builders import dataset, pull_request_record, repo, valid_dataset

_O_R = repo("o/r")
_A_B = repo("a/b")


def _saved(
    stored: int = 20, search_sum: int | None = 20, searches_at_cap: int = 0
) -> CollectionQcRecord:
    return CollectionQcRecord(_O_R, stored, search_sum, 0, searches_at_cap, 0, 0)


def test_a_matching_row_passes_and_comes_back_unchanged() -> None:
    verdict = check_collection_quality(valid_dataset(), [_saved()])

    assert verdict.violations == ()
    assert verdict.records == (_saved(),)


def test_the_storage_count_is_read_again_from_the_data() -> None:
    verdict = check_collection_quality(valid_dataset(), [_saved(stored=7, search_sum=20)])

    assert verdict.violations == ()
    assert verdict.records[0].stored_prs == 20


def test_a_storage_that_differs_from_the_searches_is_a_violation_naming_the_repository() -> None:
    verdict = check_collection_quality(valid_dataset(), [_saved(search_sum=25)])

    (violation,) = verdict.violations
    assert violation.rule == "collection_qc_failed"
    assert violation.key == "o__r"
    assert "storage has 20 pull request(s) but the searches found 25" in violation.message


def test_a_search_at_the_cap_is_a_violation() -> None:
    verdict = check_collection_quality(valid_dataset(), [_saved(searches_at_cap=1)])

    assert [v.key for v in verdict.violations] == ["o__r"]
    assert "reached the 1000 result cap" in verdict.violations[0].message


def test_marked_truncated_pull_requests_are_counted_from_the_data() -> None:
    base = valid_dataset()
    truncated = tuple(replace(pr, truncated=True) for pr in base.pull_requests[:2])
    data = replace(base, pull_requests=(*truncated, *base.pull_requests[2:]))

    verdict = check_collection_quality(data, [_saved()])

    assert verdict.records[0].truncated_prs == 2
    assert "2 pull request(s) are marked truncated" in verdict.violations[0].message


def test_every_failing_repository_is_listed() -> None:
    first = pull_request_record(1, "a/b")
    second = pull_request_record(1, "o/r")
    data = dataset(pull_requests=(first, second))
    saved = [
        CollectionQcRecord(_A_B, 1, 2, 0, 0, 0, 0),
        CollectionQcRecord(_O_R, 1, 3, 0, 0, 0, 0),
    ]

    verdict = check_collection_quality(data, saved)

    assert [v.key for v in verdict.violations] == ["a__b", "o__r"]


def test_a_repository_with_stored_pull_requests_and_no_row_is_a_violation() -> None:
    verdict = check_collection_quality(valid_dataset(), [])

    (violation,) = verdict.violations
    assert violation.key == "o__r"
    assert "no collection QC row" in violation.message


def test_a_row_whose_repository_has_no_stored_pull_requests_is_checked_against_zero() -> None:
    verdict = check_collection_quality(dataset(), [_saved(stored=5, search_sum=5)])

    assert verdict.records[0].stored_prs == 0
    assert [v.key for v in verdict.violations] == ["o__r"]


def test_a_dataset_without_pull_requests_and_without_rows_passes() -> None:
    verdict = check_collection_quality(dataset(), [])

    assert verdict.violations == ()
    assert verdict.records == ()
