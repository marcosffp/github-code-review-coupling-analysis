import pytest

from revarq.application.release_metrics import release_metrics
from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.window_index import WindowIndex
from tests.fakes.contract_builders import coupling, pull_request_record, releases


def _pr(pr_id: int, window: int, full_name: str = "o/r") -> PullRequestRecord:
    return pull_request_record(pr_id, full_name, window=WindowIndex(window))


def _metrics(pr_id: int, sar: float, full_name: str = "o/r") -> PullRequestMetricsRecord:
    return PullRequestMetricsRecord(
        repo_id=_pr(pr_id, 1, full_name).repo_id,
        pr_id=pr_id,
        review_density=1.0,
        iteration_rate=1.0,
        relative_coverage=1.0,
        review_activity_score=sar,
        changed_lines=1,
        modules_ratio=0.5,
        pr_type=PullRequestType.FEAT,
    )


def test_three_releases_computed_by_hand() -> None:
    # asi: R0 = (0,5 + 0,25) / 2 = 0,375; R1 = (0,5 + 0,5) / 2 = 0,5 (o módulo sem i não conta);
    # R2 = 0,75. Deltas: vazio, 0,125, 0,25.
    # SAR do período: W1 fecha em R1 = (0,2 + 0,4) / 2 = 0,3; W2 fecha em R2 = 0,5; R0 vazio.
    couplings = [
        coupling(0, module="a", instability=0.5),
        coupling(0, module="b", instability=0.25),
        coupling(1, module="a", instability=0.5),
        coupling(1, module="b", instability=0.5),
        coupling(1, module="c", afferent=0, efferent=0, instability=None),
        coupling(2, module="a", instability=0.75),
    ]
    prs = [_pr(1, 1), _pr(2, 1), _pr(3, 2)]
    prs_metrics = [_metrics(1, 0.2), _metrics(2, 0.4), _metrics(3, 0.5)]

    r0, r1, r2 = release_metrics(couplings, prs_metrics, prs, releases(3))

    assert [r.release_index for r in (r0, r1, r2)] == [
        ReleaseIndex(0),
        ReleaseIndex(1),
        ReleaseIndex(2),
    ]
    assert (r0.asi, r1.asi, r2.asi) == (0.375, 0.5, 0.75)
    assert (r0.delta_i_release, r1.delta_i_release, r2.delta_i_release) == (None, 0.125, 0.25)
    assert r0.mean_sar_period is None
    assert r1.mean_sar_period == pytest.approx(0.3)
    assert r2.mean_sar_period == 0.5


def test_releases_without_instability_have_empty_values() -> None:
    couplings = [coupling(0, instability=0.5), coupling(2, instability=0.25)]

    r0, r1, r2 = release_metrics(couplings, [], [], releases(3))

    assert (r0.asi, r1.asi, r2.asi) == (0.5, None, 0.25)
    assert (r0.delta_i_release, r1.delta_i_release, r2.delta_i_release) == (None, None, None)
    assert (r0.mean_sar_period, r1.mean_sar_period, r2.mean_sar_period) == (None, None, None)


def test_each_repository_is_computed_apart_and_in_order() -> None:
    both = [*releases(2, "b/b"), *releases(2, "a/a")]
    couplings = [coupling(1, "a/a", instability=0.5)]

    result = release_metrics(couplings, [_metrics(1, 0.6, "b/b")], [_pr(1, 1, "b/b")], both)

    assert [(r.repo_id.value, r.release_index.position) for r in result] == [
        ("a__a", 0),
        ("a__a", 1),
        ("b__b", 0),
        ("b__b", 1),
    ]
    assert [r.mean_sar_period for r in result] == [None, None, None, 0.6]
    assert [r.asi for r in result] == [None, 0.5, None, None]


def test_no_releases_gives_no_metrics() -> None:
    assert release_metrics([], [], [], []) == ()


def test_pull_request_without_metrics_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match=r"o__r.*revarq-validate"):
        release_metrics([], [], [_pr(1, 1)], releases(2))


def test_pull_request_without_production_files_is_left_out_of_the_period_mean() -> None:
    only_tests = pull_request_record(
        2, window=WindowIndex(1), production_files=0, discussed_files=0
    )

    _, r1 = release_metrics([], [_metrics(1, 0.2)], [_pr(1, 1), only_tests], releases(2))

    assert r1.mean_sar_period == pytest.approx(0.2)


def test_coupling_of_unknown_release_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match=r"R5.*revarq-validate"):
        release_metrics([coupling(5)], [], [], releases(2))


def test_pull_request_in_a_window_without_release_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match=r"window without release.*revarq-validate"):
        release_metrics([], [_metrics(1, 0.5)], [_pr(1, 3)], releases(2))


def test_pull_request_only_in_the_fixed_grid_is_left_out_of_the_period_mean() -> None:
    only_grid = pull_request_record(2, window=None, fixed_window=4)

    _, r1 = release_metrics(
        [], [_metrics(1, 0.2), _metrics(2, 0.9)], [_pr(1, 1), only_grid], releases(2)
    )

    assert r1.mean_sar_period == pytest.approx(0.2)
