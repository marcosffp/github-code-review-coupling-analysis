from pathlib import Path

import pytest
from matplotlib import pyplot

from revarq.adapters.analysis.matplotlib_renderer import MatplotlibChartRenderer
from revarq.ports.chart_renderer import (
    ChartRenderer,
    ChartSpec,
    HistogramSpec,
    LineSeries,
    LinesSpec,
    ScatterSpec,
)

_PNG_SIGNATURE = b"\x89PNG"

_HISTOGRAM = HistogramSpec("Distribuição do SAR", "SAR", (0.1, 0.2, 0.2, 0.9), bins=5)
_LINES = LinesSpec(
    "ASI por release",
    "Release",
    "ASI",
    (
        LineSeries("a/x", (0.0, 1.0, 2.0, 3.0), (0.1, None, 0.3, 0.4)),
        LineSeries("b/y", (0.0, 1.0), (None, None)),
    ),
)
_SCATTER = ScatterSpec(
    "SAR x delta", "SAR", "delta", (0.1, 0.4, 0.5, 0.9), (1.0, 2.0, 2.5, 4.0), True
)


@pytest.mark.parametrize("spec", [_HISTOGRAM, _LINES, _SCATTER], ids=["hist", "lines", "scatter"])
def test_each_chart_kind_writes_a_png(tmp_path: Path, spec: ChartSpec) -> None:
    target = tmp_path / "chart.png"
    renderer: ChartRenderer = MatplotlibChartRenderer()

    renderer.render(spec, target)

    content = target.read_bytes()
    assert content.startswith(_PNG_SIGNATURE)
    assert len(content) > 1000


def test_missing_target_folder_is_created(tmp_path: Path) -> None:
    target = tmp_path / "graficos" / "fundo" / "h.png"

    MatplotlibChartRenderer().render(_HISTOGRAM, target)

    assert target.is_file()


def test_no_figure_is_left_open(tmp_path: Path) -> None:
    renderer = MatplotlibChartRenderer()

    specs: tuple[ChartSpec, ...] = (_HISTOGRAM, _LINES, _SCATTER)
    for index, spec in enumerate(specs):
        renderer.render(spec, tmp_path / f"{index}.png")

    assert pyplot.get_fignums() == []


def test_figure_is_closed_even_when_writing_fails(tmp_path: Path) -> None:
    with pytest.raises(OSError):  # noqa: PT011
        MatplotlibChartRenderer().render(_HISTOGRAM, tmp_path)

    assert pyplot.get_fignums() == []
    assert list(tmp_path.iterdir()) == []


def test_no_temporary_file_remains_and_target_is_replaced(tmp_path: Path) -> None:
    target = tmp_path / "chart.png"
    target.write_bytes(b"old")

    MatplotlibChartRenderer().render(_SCATTER, target)

    assert target.read_bytes().startswith(_PNG_SIGNATURE)
    assert [path.name for path in tmp_path.iterdir()] == ["chart.png"]


@pytest.mark.parametrize(
    "spec",
    [
        HistogramSpec("vazio", "x", ()),
        LinesSpec("sem séries", "x", "y", ()),
        ScatterSpec("vazio", "x", "y", (), (), True),
        ScatterSpec("um ponto", "x", "y", (1.0,), (2.0,), True),
        ScatterSpec("x constante", "x", "y", (1.0, 1.0, 1.0), (1.0, 2.0, 3.0), True),
    ],
    ids=["empty-hist", "empty-lines", "empty-scatter", "one-point", "constant-x"],
)
def test_degenerate_data_still_renders(tmp_path: Path, spec: ChartSpec) -> None:
    target = tmp_path / "d.png"

    MatplotlibChartRenderer().render(spec, target)

    assert target.read_bytes().startswith(_PNG_SIGNATURE)
