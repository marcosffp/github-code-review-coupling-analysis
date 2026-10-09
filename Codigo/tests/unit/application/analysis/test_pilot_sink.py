from revarq.application.analysis.pilot_sink import PILOT_CLASS, PilotSink
from tests.fakes.fake_analysis import FakeAnalysisSink


def test_tables_get_the_pilot_prefix_and_the_exploratory_class() -> None:
    inner = FakeAnalysisSink()

    PilotSink(inner).table("rq1_descritivas", ("a", "b"), [(1, "x"), (2, None)])

    assert inner.tables == {
        "piloto_rq1_descritivas": (
            ("a", "b", "classe"),
            [(1, "x", PILOT_CLASS), (2, None, PILOT_CLASS)],
        )
    }


def test_chart_paths_get_the_pilot_prefix() -> None:
    inner = FakeAnalysisSink()

    assert PilotSink(inner).chart_path("rq3_sar").name == "piloto_rq3_sar.png"
