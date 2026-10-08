import math
from pathlib import Path

import pytest

from revarq.adapters.analysis.csv_analysis_sink import CsvAnalysisSink
from revarq.domain.errors import ContractViolation
from revarq.ports.analysis_sink import AnalysisSink


def _sink(tmp_path: Path) -> CsvAnalysisSink:
    return CsvAnalysisSink(tmp_path / "analise", tmp_path / "graficos")


def test_it_satisfies_the_port(tmp_path: Path) -> None:
    sink: AnalysisSink = _sink(tmp_path)

    assert sink.chart_path("rq1_hist_sar") == tmp_path / "graficos" / "rq1_hist_sar.png"


def test_floats_use_six_significant_digits_and_missing_is_empty(tmp_path: Path) -> None:
    sink = _sink(tmp_path)

    sink.table(
        "rq1_x",
        ["escopo", "n", "media", "vazio"],
        [("geral", 3, 0.1234567, None), ("python", 0, 2.0, None), ("x", 10, -0.0, None)],
    )

    content = (tmp_path / "analise" / "rq1_x.csv").read_bytes().decode("utf-8")
    assert content == "escopo,n,media,vazio\ngeral,3,0.123457,\npython,0,2,\nx,10,0,\n"


def test_tiny_values_keep_their_significant_digits(tmp_path: Path) -> None:
    sink = _sink(tmp_path)

    sink.table("rq3_p", ["p", "coeficiente", "grande"], [(1e-9, 3.2e-5, 1234567.0)])

    content = (tmp_path / "analise" / "rq3_p.csv").read_text(encoding="utf-8")
    assert content == "p,coeficiente,grande\n1e-09,3.2e-05,1.23457e+06\n"


def test_integers_are_written_without_decimals(tmp_path: Path) -> None:
    _sink(tmp_path).table("rq1_i", ["n"], [(0,), (12,)])

    assert (tmp_path / "analise" / "rq1_i.csv").read_text() == "n\n0\n12\n"


def test_text_is_quoted_when_needed_and_kept_utf8(tmp_path: Path) -> None:
    sink = _sink(tmp_path)

    sink.table("rq2_t", ["linguagem", "nota"], [("typescript", 'a,"b"'), ("ação", "ok")])

    content = (tmp_path / "analise" / "rq2_t.csv").read_text(encoding="utf-8")
    assert content == 'linguagem,nota\ntypescript,"a,""b"""\nação,ok\n'


def test_table_without_rows_has_only_the_header(tmp_path: Path) -> None:
    _sink(tmp_path).table("rq3_vazia", ["termo", "p"], [])

    assert (tmp_path / "analise" / "rq3_vazia.csv").read_text() == "termo,p\n"


def test_rows_may_be_a_generator(tmp_path: Path) -> None:
    _sink(tmp_path).table("rq1_g", ["a"], ((index,) for index in range(3)))

    assert (tmp_path / "analise" / "rq1_g.csv").read_text() == "a\n0\n1\n2\n"


def test_rewriting_replaces_the_file_and_leaves_no_temporary_file(tmp_path: Path) -> None:
    sink = _sink(tmp_path)
    sink.table("rq1_x", ["a"], [(1,)])

    sink.table("rq1_x", ["a"], [(2,)])

    folder = tmp_path / "analise"
    assert [path.name for path in folder.iterdir()] == ["rq1_x.csv"]
    assert (folder / "rq1_x.csv").read_text() == "a\n2\n"


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_numbers_are_rejected_without_touching_the_file(
    tmp_path: Path, bad: float
) -> None:
    sink = _sink(tmp_path)
    sink.table("rq1_x", ["a"], [(1,)])

    with pytest.raises(ContractViolation):
        sink.table("rq1_x", ["a"], [(1,), (bad,)])

    folder = tmp_path / "analise"
    assert [path.name for path in folder.iterdir()] == ["rq1_x.csv"]
    assert (folder / "rq1_x.csv").read_text() == "a\n1\n"


def test_row_with_wrong_width_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ContractViolation):
        _sink(tmp_path).table("rq1_x", ["a", "b"], [(1,)])


@pytest.mark.parametrize("name", ["", "Rq1", "rq1.csv", "../fora", "rq 1"])
def test_invalid_slug_is_rejected(tmp_path: Path, name: str) -> None:
    sink = _sink(tmp_path)

    with pytest.raises(ContractViolation):
        sink.table(name, ["a"], [])
    with pytest.raises(ContractViolation):
        sink.chart_path(name)
    assert not (tmp_path / "analise").exists()
