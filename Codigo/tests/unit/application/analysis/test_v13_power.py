import pytest

from revarq.application.analysis.v13_common import design_effective_n


def test_effective_n_is_bounded_by_the_number_of_repositories_and_by_n() -> None:
    sizes = [10, 10, 10, 10]  # 40 observações em 4 repositórios

    assert design_effective_n(sizes, 0.0) == pytest.approx(40)  # sem dependência vale n
    assert design_effective_n(sizes, 1.0) == pytest.approx(4)  # dependência total vale G
    assert design_effective_n(sizes, 0.1) == pytest.approx(40 / (1 + 9 * 0.1))


def test_effective_n_falls_back_to_the_number_of_repositories_without_an_icc() -> None:
    assert design_effective_n([5, 7, 0], None) == 2
    assert design_effective_n([], 0.2) == 0


def test_a_negative_or_oversized_icc_is_clamped() -> None:
    assert design_effective_n([10, 10], -0.5) == pytest.approx(20)
    assert design_effective_n([10, 10], 2.0) == pytest.approx(2)
