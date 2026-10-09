import numpy
import pytest

from revarq.application.analysis.quantiles import clip_to_percentiles, percentile
from revarq.domain.errors import ContractViolation


@pytest.mark.parametrize("q", [0, 1, 25, 50, 66.6, 99, 100])
@pytest.mark.parametrize("size", [1, 2, 7, 100])
def test_percentile_matches_numpy(q: float, size: int) -> None:
    values = list(numpy.random.default_rng(size).normal(size=size))

    assert percentile(values, q) == pytest.approx(float(numpy.percentile(values, q)))


def test_percentile_by_hand() -> None:
    assert percentile([4.0, 1.0, 3.0, 2.0], 50) == 2.5
    assert percentile([10.0], 99) == 10.0


@pytest.mark.parametrize(("values", "q"), [([], 50), ([1.0], -1), ([1.0], 101)])
def test_percentile_rejects_bad_input(values: list[float], q: float) -> None:
    with pytest.raises(ContractViolation):
        percentile(values, q)


def test_clip_limits_the_tails_to_the_percentiles() -> None:
    values = [float(v) for v in range(1, 101)] + [1000.0, -1000.0]

    clipped = clip_to_percentiles(values, (1.0, 99.0))

    low, high = numpy.percentile(values, [1, 99])
    assert min(clipped) == pytest.approx(float(low))
    assert max(clipped) == pytest.approx(float(high))
    assert clipped[10] == values[10]
    assert len(clipped) == len(values)


def test_clip_of_an_empty_series_is_empty() -> None:
    assert clip_to_percentiles([], (1.0, 99.0)) == []
