from datetime import UTC, datetime

from revarq.domain.funnel.criteria import evaluate_t1, evaluate_t2, evaluate_t5
from revarq.domain.funnel.thresholds import FunnelV13Thresholds

T = FunnelV13Thresholds()


def test_t1_rejects_fork_mirror_and_unavailable_only() -> None:
    assert evaluate_t1(is_fork=False, is_mirror=False).state == "PASSA"
    assert evaluate_t1(is_fork=True, is_mirror=False).state == "REPROVA"
    assert evaluate_t1(is_fork=False, is_mirror=True).state == "REPROVA"
    assert evaluate_t1(is_fork=False, is_mirror=False, unavailable=True).detail.endswith(
        "unavailable"
    )


def test_t2_accepts_only_the_two_languages() -> None:
    assert evaluate_t2("Python").state == "PASSA"
    assert evaluate_t2("typescript").state == "PASSA"
    assert evaluate_t2("Rust").state == "REPROVA"
    assert evaluate_t2(None).state == "REPROVA"


def test_t5_boundary_is_inclusive() -> None:
    assert evaluate_t5(datetime(2023, 7, 1, 0, 0, tzinfo=UTC), T).state == "PASSA"
    assert evaluate_t5(datetime(2023, 6, 30, 23, 59, tzinfo=UTC), T).state == "REPROVA"
