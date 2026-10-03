from collections.abc import Callable
from pathlib import Path

import pytest

from revarq.domain.errors import ContractViolation
from revarq.ports.chart_renderer import (
    ChartRenderer,
    ChartSpec,
    HistogramSpec,
    LineSeries,
    LinesSpec,
    ScatterSpec,
)


class _RecordingRenderer:
    def __init__(self) -> None:
        self.calls: list[tuple[ChartSpec, Path]] = []

    def render(self, spec: ChartSpec, target: Path) -> None:
        self.calls.append((spec, target))


def test_structural_implementation_satisfies_port() -> None:
    renderer = _RecordingRenderer()
    port: ChartRenderer = renderer
    spec = HistogramSpec("t", "x", (1.0, 2.0))

    port.render(spec, Path("a.png"))

    assert renderer.calls == [(spec, Path("a.png"))]
    assert spec.bins == 20


def test_valid_specs_are_accepted() -> None:
    series = LineSeries("r", (0.0, 1.0), (0.5, None))

    assert LinesSpec("t", "x", "y", (series,)).series == (series,)
    assert ScatterSpec("t", "x", "y", (1.0,), (2.0,), fit_line=True).fit_line


@pytest.mark.parametrize(
    "build",
    [
        lambda: HistogramSpec("", "x", (1.0,)),
        lambda: HistogramSpec("  ", "x", (1.0,)),
        lambda: HistogramSpec("t", "x", (1.0,), bins=0),
        lambda: HistogramSpec("t", "x", (float("nan"),)),
        lambda: LineSeries("r", (0.0, 1.0), (0.5,)),
        lambda: LineSeries("r", (float("inf"),), (0.5,)),
        lambda: LineSeries("r", (0.0,), (float("nan"),)),
        lambda: LinesSpec("", "x", "y", ()),
        lambda: ScatterSpec("", "x", "y", (1.0,), (1.0,)),
        lambda: ScatterSpec("t", "x", "y", (1.0, 2.0), (1.0,)),
        lambda: ScatterSpec("t", "x", "y", (1.0,), (float("inf"),)),
    ],
)
def test_invalid_specs_are_rejected(build: Callable[[], object]) -> None:
    with pytest.raises(ContractViolation):
        build()
