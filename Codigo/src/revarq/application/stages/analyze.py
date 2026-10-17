"""Etapa 11: roda as análises das RQ1 a RQ4 do protocolo e as exploratórias do piloto."""

from collections.abc import Callable
from dataclasses import dataclass, field

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.pilot_rq1 import analyze_pilot_rq1
from revarq.application.analysis.pilot_rq2 import analyze_pilot_rq2
from revarq.application.analysis.pilot_rq3 import analyze_pilot_rq3
from revarq.application.analysis.pilot_rq4 import analyze_pilot_rq4
from revarq.application.analysis.pilot_sink import PilotSink
from revarq.application.analysis.power_report import POWER_HEADER, RELIABILITY_HEADER, RqReport
from revarq.application.analysis.rq1 import analyze_rq1
from revarq.application.analysis.rq2 import analyze_rq2
from revarq.application.analysis.rq3 import analyze_rq3
from revarq.application.analysis.rq4 import analyze_rq4
from revarq.application.analysis.v13_common import Confirmatory
from revarq.application.analysis.v13_rq1 import analyze_rq1_v13
from revarq.application.analysis.v13_rq2 import analyze_rq2_v13
from revarq.application.analysis.v13_rq3 import analyze_rq3_v13
from revarq.application.analysis.v13_rq4 import analyze_rq4_v13
from revarq.application.analysis.v13_run import rq4_is_confirmatory, write_confirmatory
from revarq.domain.errors import PermanentError, RevarqError
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.study_analysis_input import StudyAnalysisInput
from revarq.ports.analysis_sink import AnalysisSink
from revarq.ports.analysis_source import AnalysisSource
from revarq.ports.chart_renderer import ChartRenderer
from revarq.ports.run_logger import RunLogger
from revarq.ports.statistical_tests import StatisticalTests
from revarq.ports.study_analysis_source import StudyAnalysisSource
from revarq.ports.study_statistics import StudyStatistics
from revarq.ports.study_v13_source import StudyV13Source

__all__ = ["Analyze", "StudySetup"]

_PILOT_SKIPPED = "pilot analyses skipped: {reason}"


@dataclass(frozen=True, slots=True)
class StudySetup:
    """O que as análises do protocolo precisam; sem isto só as do piloto rodam."""

    source: StudyAnalysisSource
    stats: StudyStatistics
    settings: AnalysisSettings = field(default_factory=AnalysisSettings)
    seed: int = 42
    v13_source: StudyV13Source | None = None
    legacy: bool = True
    """``False`` no fluxo v1.3 (grade ``calendar``): as ``rq1`` a ``rq4`` do Plano 11 pedem tabelas
    da medição por PR (``metricas_pr_sar``, ``metricas_modulo_janela``, ``pr_arestas``) que esse
    fluxo não produz, então não rodam; as análises ``_v13`` rodam."""

    def context(self) -> AnalysisContext:
        return AnalysisContext(self.stats, self.settings, self.seed)


class Analyze:
    """Lê os consolidados e grava as tabelas e os gráficos das análises.

    As análises do protocolo (``rq1`` a ``rq4``, sobre ``metricas_pr_sar`` e
    ``metricas_modulo_janela``) gravam ``analise/rq*``; as do piloto (sobre ``metricas_pr`` e
    ``delta_pr``) continuam iguais e gravam ``analise/piloto_rq*``, rotuladas como exploratórias.
    Uma análise que falha com ``RevarqError`` é registrada em ``logger.failure`` e as demais
    ainda rodam; no fim, se alguma falhou, a etapa levanta ``PermanentError`` listando-as.
    Sem ``study``, só o piloto roda e dados ausentes abortam antes de qualquer análise; com
    ``study``, a falta dos dados do piloto (comum numa coleta nova, sem ``delta_pr``) só pula
    as análises do piloto.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - o piloto e o protocolo compartilham a etapa
        self,
        source: AnalysisSource,
        stats: StatisticalTests,
        charts: ChartRenderer,
        sink: AnalysisSink,
        logger: RunLogger,
        study: StudySetup | None = None,
    ) -> None:
        self._source = source
        self._stats = stats
        self._charts = charts
        self._sink = sink
        self._logger = logger
        self._study = study

    def run(self) -> None:
        """Roda as análises do protocolo e depois as do piloto, cada uma isolada das outras."""
        pilot = self._pilot_data()
        reports: list[RqReport] = []
        confirmatory: list[Confirmatory] = []
        analyses = (
            self._study_analyses(reports)
            + self._v13_analyses(confirmatory)
            + self._pilot_analyses(pilot)
        )
        failed = [name for name, run in analyses if not self._attempt(name, run)]
        self._write_gates(reports)
        self._write_v13(confirmatory)
        if failed:
            raise PermanentError(f"analyses failed: {', '.join(failed)}")

    def _pilot_data(self) -> AnalysisInput | None:
        try:
            return self._source.load()
        except RevarqError as error:
            if self._study is None:
                raise
            self._logger.info(_PILOT_SKIPPED.format(reason=error))
            return None

    def _pilot_analyses(self, data: AnalysisInput | None) -> list[tuple[str, Callable[[], None]]]:
        if data is None:
            return []
        stats, charts, logger = self._stats, self._charts, self._logger
        sink = PilotSink(self._sink)
        return [
            ("piloto_rq1", lambda: analyze_pilot_rq1(data, stats, charts, sink)),
            ("piloto_rq2", lambda: analyze_pilot_rq2(data, stats, charts, sink)),
            ("piloto_rq3", lambda: analyze_pilot_rq3(data, stats, charts, sink, logger=logger)),
            ("piloto_rq4", lambda: analyze_pilot_rq4(data, stats, charts, sink, logger=logger)),
        ]

    def _study_analyses(self, reports: list[RqReport]) -> list[tuple[str, Callable[[], None]]]:
        study = self._study
        if study is None:
            return []
        if not study.legacy:
            self._logger.info("protocol analyses of the per-PR measurement skipped (v1.3 flow)")
            return []
        charts, sink, context = self._charts, self._sink, study.context()
        loaded = _Loaded(study.source)
        return [
            ("rq1", lambda: analyze_rq1(loaded.get(), study.stats, charts, sink)),
            ("rq2", lambda: analyze_rq2(loaded.get(), study.stats, charts, sink)),
            ("rq3", lambda: reports.append(analyze_rq3(loaded.get(), context, charts, sink))),
            ("rq4", lambda: reports.append(analyze_rq4(loaded.get(), context, charts, sink))),
        ]

    def _v13_analyses(self, results: list[Confirmatory]) -> list[tuple[str, Callable[[], None]]]:
        """RQ3 (C1) e RQ4 (C2) sobre as tabelas ``_v13``; sem elas (etapa não rodou) são puladas."""
        study = self._study
        source = None if study is None else study.v13_source
        if study is None or source is None:
            return []
        data = source.load()
        if not (data.module_pairs or data.repository_windows or data.repositories):
            self._logger.info("v13 analyses skipped: run revarq-compute-study-metrics first")
            return []
        context, charts, sink = study.context(), self._charts, self._sink
        return [
            ("rq1_v13", lambda: analyze_rq1_v13(data, context, sink)),
            ("rq2_v13", lambda: analyze_rq2_v13(data, context, sink)),
            ("rq3_v13", lambda: results.append(analyze_rq3_v13(data, context, charts, sink))),
            (
                "rq4_v13",
                lambda: results.append(
                    analyze_rq4_v13(
                        data, context, charts, sink, principal=rq4_is_confirmatory(data)
                    )
                ),
            ),
        ]

    def _write_v13(self, results: list[Confirmatory]) -> None:
        """Holm, rótulos e poder do que as análises v1.3 entregaram (nada, se nenhuma rodou)."""
        study = self._study
        source = None if study is None else study.v13_source
        if not results or study is None or source is None:
            return
        write_confirmatory(source.load(), study.context(), results, self._sink)

    def _write_gates(self, reports: list[RqReport]) -> None:
        """Grava ``poder`` e ``confiabilidade_sar`` com o que as análises principais entregaram.

        A confiabilidade é a mesma em todas as análises (mesmos PRs e semente); vale a da
        primeira que rodou. Sem nenhuma análise principal, nada é gravado.
        """
        if not reports:
            return
        self._sink.table("poder", POWER_HEADER, [row for r in reports for row in r.power_rows])
        self._sink.table("confiabilidade_sar", RELIABILITY_HEADER, reports[0].reliability_rows)

    def _attempt(self, name: str, analysis: Callable[[], None]) -> bool:
        try:
            analysis()
        except RevarqError as error:
            self._logger.failure(name, str(error))
            return False
        self._logger.info(f"{name} done")
        return True


class _Loaded:
    """Lê as tabelas do protocolo na primeira análise que as pede e reaproveita o resultado."""

    def __init__(self, source: StudyAnalysisSource) -> None:
        self._source = source
        self._data: StudyAnalysisInput | None = None
        self._error: RevarqError | None = None

    def get(self) -> StudyAnalysisInput:
        if self._error is not None:
            raise self._error
        if self._data is None:
            try:
                self._data = self._source.load()
            except RevarqError as error:
                self._error = error
                raise
        return self._data
