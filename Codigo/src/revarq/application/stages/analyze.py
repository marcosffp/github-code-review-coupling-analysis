"""Etapa 11: roda as análises das RQ1 a RQ4 sobre os dados consolidados."""

from collections.abc import Callable

from revarq.application.analysis.rq1 import analyze_rq1
from revarq.application.analysis.rq2 import analyze_rq2
from revarq.application.analysis.rq3 import analyze_rq3
from revarq.application.analysis.rq4 import analyze_rq4
from revarq.domain.errors import PermanentError, RevarqError
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.ports.analysis_sink import AnalysisSink
from revarq.ports.analysis_source import AnalysisSource
from revarq.ports.chart_renderer import ChartRenderer
from revarq.ports.run_logger import RunLogger
from revarq.ports.statistical_tests import StatisticalTests

__all__ = ["Analyze"]

type _Analysis = Callable[[AnalysisInput], None]


class Analyze:
    """Lê os consolidados e grava as tabelas e os gráficos das quatro análises.

    Uma análise que falha com ``RevarqError`` é registrada em ``logger.failure`` e as demais
    ainda rodam; no fim, se alguma falhou, a etapa levanta ``PermanentError`` listando-as.
    """

    def __init__(
        self,
        source: AnalysisSource,
        stats: StatisticalTests,
        charts: ChartRenderer,
        sink: AnalysisSink,
        logger: RunLogger,
    ) -> None:
        self._source = source
        self._stats = stats
        self._charts = charts
        self._sink = sink
        self._logger = logger

    def run(self) -> None:
        """Roda RQ1 a RQ4 em ordem; dados ausentes abortam antes de qualquer análise."""
        data = self._source.load()
        failed = [name for name, run in self._analyses() if not self._attempt(name, run, data)]
        if failed:
            raise PermanentError(f"analyses failed: {', '.join(failed)}")

    def _analyses(self) -> list[tuple[str, _Analysis]]:
        stats, charts, sink, logger = self._stats, self._charts, self._sink, self._logger
        return [
            ("rq1", lambda data: analyze_rq1(data, stats, charts, sink)),
            ("rq2", lambda data: analyze_rq2(data, stats, charts, sink)),
            ("rq3", lambda data: analyze_rq3(data, stats, charts, sink, logger=logger)),
            ("rq4", lambda data: analyze_rq4(data, stats, charts, sink, logger=logger)),
        ]

    def _attempt(self, name: str, analysis: _Analysis, data: AnalysisInput) -> bool:
        try:
            analysis(data)
        except RevarqError as error:
            self._logger.failure(name, str(error))
            return False
        self._logger.info(f"{name} done")
        return True
