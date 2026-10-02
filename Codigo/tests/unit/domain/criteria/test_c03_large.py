from dataclasses import replace

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c03_large import LargeRepositoryCriterion
from tests.fakes.fake_evidence import FakeEvidence


def _evidence(stars: int, merged_pr_total: int) -> FakeEvidence:
    base = FakeEvidence()
    metadata = replace(base.metadata(), stars=stars, merged_pr_total=merged_pr_total)
    return replace(base, repository_metadata=metadata)


def _criterion() -> LargeRepositoryCriterion:
    return LargeRepositoryCriterion(AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C3"


def test_passes_above_both_thresholds() -> None:
    result = _criterion().evaluate(_evidence(5000, 2000))

    assert result.passed is True
    assert result.code == "C3"


def test_passes_exactly_at_both_thresholds() -> None:
    assert _criterion().evaluate(_evidence(1000, 500)).passed is True


def test_fails_below_the_star_threshold() -> None:
    result = _criterion().evaluate(_evidence(850, 600))

    assert result.passed is False
    assert result.detail == "stars=850 < 1000"


def test_fails_below_the_merged_pr_threshold() -> None:
    result = _criterion().evaluate(_evidence(1000, 499))

    assert result.passed is False
    assert result.detail == "merged_pr_total=499 < 500"


def test_reports_both_failures() -> None:
    result = _criterion().evaluate(_evidence(1, 2))

    assert result.passed is False
    assert result.detail == "stars=1 < 1000; merged_pr_total=2 < 500"


def test_uses_the_configured_thresholds() -> None:
    criterion = LargeRepositoryCriterion(AcceptanceThresholds(min_stars=10, min_merged_prs_total=5))

    assert criterion.evaluate(_evidence(10, 5)).passed is True
    assert criterion.evaluate(_evidence(9, 5)).passed is False


def test_pass_detail_shows_measured_value_and_threshold() -> None:
    assert _criterion().evaluate(_evidence(1000, 500)).detail == (
        "stars=1000 >= 1000; merged_pr_total=500 >= 500"
    )
