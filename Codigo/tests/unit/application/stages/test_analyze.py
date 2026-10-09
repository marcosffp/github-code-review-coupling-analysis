import pytest

from revarq.application.stages.analyze import Analyze
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.language import Language
from revarq.ports.statistical_tests import Descriptives
from tests.fakes.analysis_builders import pr_metrics, release_metrics_record
from tests.fakes.contract_builders import pull_request_record, repo
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer, FakeStatisticalTests
from tests.fakes.fake_run_logger import FakeRunLogger

_LANGUAGES = {repo("o/p"): Language.PYTHON}
_RQ_PREFIXES = ("piloto_rq1_", "piloto_rq2_", "piloto_rq3_", "piloto_rq4_")


class _Source:
    def __init__(self, data: AnalysisInput | None = None, error: Exception | None = None) -> None:
        self._data = data
        self._error = error

    def load(self) -> AnalysisInput:
        if self._error is not None:
            raise self._error
        assert self._data is not None
        return self._data


def _data() -> AnalysisInput:
    return AnalysisInput(
        _LANGUAGES,
        (pr_metrics(1, "o/p"),),
        (release_metrics_record(0, "o/p"),),
        (pull_request_record(1, "o/p"),),
    )


def _stage(
    source: _Source, stats: FakeStatisticalTests | None = None
) -> tuple[Analyze, FakeAnalysisSink, FakeRunLogger]:
    sink, logger = FakeAnalysisSink(), FakeRunLogger()
    stage = Analyze(source, stats or FakeStatisticalTests(), FakeChartRenderer(), sink, logger)
    return stage, sink, logger


def test_the_four_analyses_write_their_tables() -> None:
    stage, sink, logger = _stage(_Source(_data()))

    stage.run()

    for prefix in _RQ_PREFIXES:
        assert any(name.startswith(prefix) for name in sink.tables), prefix
    assert logger.infos == [
        "piloto_rq1 done",
        "piloto_rq2 done",
        "piloto_rq3 done",
        "piloto_rq4 done",
    ]
    assert logger.failures == []


def test_a_failing_analysis_does_not_stop_the_others() -> None:
    def broken(values: object) -> Descriptives:
        raise ContractViolation("boom")

    stage, sink, logger = _stage(_Source(_data()), FakeStatisticalTests(descriptives=broken))

    with pytest.raises(PermanentError, match="analyses failed: piloto_rq1"):
        stage.run()

    assert logger.failures == [("piloto_rq1", "boom")]
    assert any(name.startswith("piloto_rq2_") for name in sink.tables)
    assert any(name.startswith("piloto_rq4_") for name in sink.tables)
    assert logger.infos == ["piloto_rq2 done", "piloto_rq3 done", "piloto_rq4 done"]


def test_missing_data_aborts_before_any_analysis() -> None:
    error = ContractViolation("run revarq-compute-metrics first")
    stage, sink, logger = _stage(_Source(error=error))

    with pytest.raises(ContractViolation, match="run revarq-compute-metrics first"):
        stage.run()

    assert sink.tables == {}
    assert logger.infos == []
