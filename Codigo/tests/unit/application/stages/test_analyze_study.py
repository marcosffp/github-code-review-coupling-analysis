from collections.abc import Sequence

import pytest

from revarq.adapters.analysis.analysis_statistics import AnalysisStatistics
from revarq.application.stages.analyze import Analyze, StudySetup
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.language import Language
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.statistical_tests import Descriptives
from tests.fakes.analysis_builders import pr_metrics, release_metrics_record
from tests.fakes.contract_builders import pull_request_record, repo
from tests.fakes.fake_analysis import FakeAnalysisSink, FakeChartRenderer, FakeStatisticalTests
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.rq3_scenarios import Rq3Scenario, rq3_input
from tests.fakes.sar_builders import module_window_sar_row

_SKIPPED = "pilot analyses skipped: run revarq-compute-metrics first"


class _PilotSource:
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error

    def load(self) -> AnalysisInput:
        if self._error is not None:
            raise self._error
        return AnalysisInput(
            {repo("o/p"): Language.PYTHON},
            (pr_metrics(1, "o/p"),),
            (release_metrics_record(0, "o/p"),),
            (pull_request_record(1, "o/p"),),
        )


class _StudySource:
    def __init__(self, data: StudyAnalysisInput | None = None, error: Exception | None = None):
        self._data = data
        self._error = error
        self.loads = 0

    def load(self) -> StudyAnalysisInput:
        self.loads += 1
        if self._error is not None:
            raise self._error
        assert self._data is not None
        return self._data


class _BrokenDescriptives(AnalysisStatistics):
    def descriptives(self, values: Sequence[float]) -> Descriptives:
        raise ContractViolation("boom")


def _study_data() -> StudyAnalysisInput:
    units = [
        module_window_sar_row(module, window, f"o/r{repo_index}", boundary=window + repo_index)
        for repo_index in range(3)
        for window in range(1, 7)
        for module in ("a", "b")
    ]
    census = rq3_input(Rq3Scenario(effect=0.3, repos=4, prs_per_repo=20))
    return StudyAnalysisInput(census.pull_requests, census.pr_edges, tuple(units))


def _stage(
    pilot: _PilotSource,
    study: _StudySource,
    stats: AnalysisStatistics | None = None,
    *,
    legacy: bool = True,
) -> tuple[Analyze, FakeAnalysisSink, FakeRunLogger]:
    sink, logger = FakeAnalysisSink(), FakeRunLogger()
    setup = StudySetup(
        study,
        stats or AnalysisStatistics(),
        AnalysisSettings(bootstrap_replicates=40),
        legacy=legacy,
    )
    stage = Analyze(pilot, FakeStatisticalTests(), FakeChartRenderer(), sink, logger, setup)
    return stage, sink, logger


def _has(sink: FakeAnalysisSink, prefix: str) -> bool:
    return any(name.startswith(prefix) for name in sink.tables)


def test_the_protocol_analyses_write_rq_tables_and_the_pilot_keeps_its_own() -> None:
    study = _StudySource(_study_data())
    stage, sink, logger = _stage(_PilotSource(), study)

    stage.run()

    assert [_has(sink, p) for p in ("rq1_", "rq2_", "rq3_", "rq4_", "piloto_rq1_")] == [True] * 5
    assert {"poder", "confiabilidade_sar"} <= set(sink.tables)
    assert study.loads == 1
    assert logger.infos[:4] == ["rq1 done", "rq2 done", "rq3 done", "rq4 done"]
    assert [row[0] for row in sink.tables["poder"][1]] == ["rq3", "rq4"]
    assert logger.failures == []


def test_the_v13_flow_does_not_run_the_per_pr_protocol_analyses_nor_fail_for_them() -> None:
    study = _StudySource(error=ContractViolation("run revarq-compute-metrics first"))
    stage, sink, logger = _stage(_PilotSource(), study, legacy=False)

    stage.run()  # não levanta: as rq1 a rq4 do Plano 11 não são tentadas

    assert study.loads == 0
    assert logger.failures == []
    assert not _has(sink, "rq1_")
    assert any("skipped (v1.3 flow)" in line for line in logger.infos)


def test_missing_pilot_data_only_skips_the_pilot_when_the_study_is_configured() -> None:
    pilot = _PilotSource(ContractViolation("run revarq-compute-metrics first"))
    stage, sink, logger = _stage(pilot, _StudySource(_study_data()))

    stage.run()

    assert _has(sink, "rq1_")
    assert not _has(sink, "piloto_")
    assert _SKIPPED in logger.infos


def test_a_failing_protocol_analysis_does_not_stop_the_others() -> None:
    stage, sink, logger = _stage(_PilotSource(), _StudySource(_study_data()), _BrokenDescriptives())

    with pytest.raises(PermanentError, match="analyses failed: rq1"):
        stage.run()

    assert logger.failures == [("rq1", "boom")]
    assert [_has(sink, p) for p in ("rq2_", "piloto_rq4_")] == [True, True]


def test_missing_study_tables_fail_each_protocol_analysis_without_stopping_the_pilot() -> None:
    stage, sink, logger = _stage(_PilotSource(), _StudySource(StudyAnalysisInput((), (), ())))

    with pytest.raises(PermanentError, match="analyses failed: rq1, rq2, rq3, rq4"):
        stage.run()

    assert [name for name, _ in logger.failures] == ["rq1", "rq2", "rq3", "rq4"]
    assert _has(sink, "piloto_rq1_")
    assert "poder" not in sink.tables


def test_a_loader_error_is_reported_for_every_protocol_analysis_after_one_read() -> None:
    study = _StudySource(error=ContractViolation("duplicated PR metric row"))
    stage, _, logger = _stage(_PilotSource(), study)

    with pytest.raises(PermanentError, match="analyses failed: rq1, rq2, rq3, rq4"):
        stage.run()

    assert study.loads == 1
    assert len(logger.failures) == 4


def test_rq3_failing_alone_leaves_the_other_protocol_analyses_and_keeps_the_rq4_power() -> None:
    data = _study_data()
    without_edges = StudyAnalysisInput(data.pull_requests, (), data.module_windows)
    stage, sink, logger = _stage(_PilotSource(), _StudySource(without_edges))

    with pytest.raises(PermanentError, match="analyses failed: rq3"):
        stage.run()

    assert [name for name, _ in logger.failures] == ["rq3"]
    assert [_has(sink, "rq1_"), _has(sink, "rq2_"), _has(sink, "rq4_")] == [True] * 3
    assert [row[0] for row in sink.tables["poder"][1]] == ["rq4"]
