"""RQ3 (C1), documento v1.3 7.1: a atividade de revisão do módulo e a mudança de acoplamento.

Parte A (principal): logística de ``churn_entre > 0`` sobre o SAR residual do módulo, o log dos
arquivos do módulo em ``S_{k-1}``, o log do nº de PRs do módulo na janela (volume de mudança, que
puxa o churn por construção) e a linguagem, com erro padrão agrupado por repositório. Parte B: OLS
de ``log(churn_entre)`` entre os pares com churn. ΔI, ``churn_total`` e as arestas adicionadas são
secundários. As sensibilidades são exposição defasada, SAR encolhido, par final de 41 dias e
retirada de cada linguagem. O efeito principal é a razão de chances por +1 DP de SAR residual, em
log, e vale **dentro do repositório** (o SAR residual é centrado em cada repositório). A tabela
``rq3_v13_prevalencia`` é a guarda pré-declarada: prevalência de ``churn_entre > 0`` entre 10% e
90% e ao menos 10 eventos (e 10 não eventos) por parâmetro.
"""

import math
import statistics
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.regression_rows import REGRESSION_HEADER, regression_rows
from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY, CLASS_PRINCIPAL
from revarq.application.analysis.v13_common import Confirmatory
from revarq.domain.inference.confirmatory import log_odds_sesoi
from revarq.domain.inference.regression_fit import RegressionFit, RegressionKind
from revarq.domain.models.study_metrics_records import ModulePairRecord
from revarq.domain.models.study_v13_input import StudyV13Input
from revarq.domain.study.reliability import reliability
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.chart_renderer import ChartRenderer, ScatterSpec

__all__ = ["analyze_rq3_v13"]

_RQ: Final = "rq3"
_TEST: Final = "logit_churn_entre>0~sar_residual"
_EXPOSURE: Final = "sar_residual"
_NINETY_DAY_PAIRS: Final = 13
_WILD_BELOW: Final = 50
_PREVALENCE_LOW: Final = 0.10
_PREVALENCE_HIGH: Final = 0.90
_EVENTS_PER_PARAMETER: Final = 10
PREVALENCE_HEADER: Final = (
    "desfecho",
    "n_pares",
    "eventos",
    "prevalencia",
    "eventos_por_parametro",
    "guarda",
)

type _Value = Callable[[ModulePairRecord], float | None]


@dataclass(frozen=True, slots=True)
class _Spec:
    response: _Value
    exposure: _Value
    kind: RegressionKind = "ols"
    name: str = _EXPOSURE


def _residual(row: ModulePairRecord) -> float | None:
    return row.sar_residual


def _shrunk(row: ModulePairRecord) -> float | None:
    return row.sar_shrunk


def _any_churn(row: ModulePairRecord) -> float | None:
    return None if row.churn_between is None else float(row.churn_between > 0)


def _log_churn(row: ModulePairRecord) -> float | None:
    if row.churn_between is None or row.churn_between == 0:
        return None
    return math.log(row.churn_between)


def _added(row: ModulePairRecord) -> float | None:
    return None if row.churn_added is None else float(row.churn_added > 0)


def _log_added(row: ModulePairRecord) -> float | None:
    if row.churn_added is None or row.churn_added == 0:
        return None
    return math.log(row.churn_added)


def _log1p_total(row: ModulePairRecord) -> float | None:
    return None if row.churn_total is None else math.log1p(row.churn_total)


_MAIN = _Spec(_any_churn, _residual, "logit")


def analyze_rq3_v13(
    data: StudyV13Input,
    context: AnalysisContext,
    charts: ChartRenderer,
    sink: AnalysisSink,
) -> Confirmatory:
    """Grava ``rq3_v13_principal``, ``rq3_v13_secundarias``, ``rq3_v13_robustez`` e o gráfico
    ``rq3_v13_sar_residual_churn``; devolve o teste confirmatório C1 para Holm e poder.

    Unidade: módulo x par de 90 dias com SAR residual (3 PRs ou mais), churn definido e o módulo
    presente nos dois snapshots. Pares indisponíveis saem do teste (a tabela guarda o motivo).
    """
    pairs = [row for row in data.require_module_pairs() if row.pair <= _NINETY_DAY_PAIRS]
    main = _usable(pairs, _MAIN)
    fit = _fit(context, main, _MAIN)
    wild = _wild_p(context, main)
    principal = regression_rows("parte_a", fit, CLASS_PRINCIPAL)
    if wild is not None:
        principal.append(_wild_row(fit, wild))
    sink.table("rq3_v13_principal", REGRESSION_HEADER, principal)
    prevalence = _prevalence(pairs, main)
    sink.table("rq3_v13_prevalencia", PREVALENCE_HEADER, prevalence)
    sink.table("rq3_v13_secundarias", REGRESSION_HEADER, _secondary(context, pairs))
    sink.table("rq3_v13_robustez", REGRESSION_HEADER, _robustness(context, data, pairs, main))
    charts.render(_scatter(main), sink.chart_path("rq3_v13_sar_residual_churn"))
    return replace(_confirmatory(fit, main, wild), guard_ok=_guard_ok(prevalence))


def _usable(rows: Sequence[ModulePairRecord], spec: _Spec) -> list[ModulePairRecord]:
    found = [
        row
        for row in rows
        if spec.response(row) is not None and spec.exposure(row) is not None and row.files_before
    ]
    return sorted(found, key=lambda r: (r.repo_id.value, r.module, r.pair))


def _predictors(rows: Sequence[ModulePairRecord], spec: _Spec) -> dict[str, list[float | str]]:
    return {
        spec.name: [_value(spec.exposure, row) for row in rows],
        "log_arquivos": [math.log(row.files_before or 1) for row in rows],
        "log_prs_modulo": [math.log(row.prs or 1) for row in rows],
        "linguagem": [row.language.value for row in rows],
    }


def _value(getter: _Value, row: ModulePairRecord) -> float:
    value = getter(row)
    assert value is not None  # as linhas já foram filtradas por _usable
    return value


def _fit(context: AnalysisContext, rows: Sequence[ModulePairRecord], spec: _Spec) -> RegressionFit:
    clusters = len({row.repo_id.value for row in rows})
    if not rows:
        return RegressionFit(spec.kind, "insufficient_data", (), None, 0, clusters, (), "no pair")
    y = [_value(spec.response, row) for row in rows]
    clusters_of = [row.repo_id.value for row in rows]
    fit = context.stats.fit_logit if spec.kind == "logit" else context.stats.fit_ols
    return fit(y, _predictors(rows, spec), clusters_of)


def _confirmatory(
    fit: RegressionFit, rows: Sequence[ModulePairRecord], wild_p: float | None
) -> Confirmatory:
    sizes = _sizes(rows)
    icc = _outcome_icc(rows)
    prevalence = _event_rate(rows)
    term = fit.term(_EXPOSURE)
    sesoi = log_odds_sesoi()
    if not fit.ok or term is None:
        return Confirmatory(
            _RQ, _TEST, "log_razao_de_chances_por_dp", fit.status, None, None, None, None, sesoi,
            fit.n, fit.n_clusters, None, sizes, True, icc, prevalence,
        )  # fmt: skip
    scale = statistics.stdev([_value(_residual, row) for row in rows])
    return Confirmatory(
        _RQ,
        _TEST,
        "log_razao_de_chances_por_dp",
        fit.status,
        term.coefficient * scale,
        term.ci_low * scale,
        term.ci_high * scale,
        term.p_value if wild_p is None else wild_p,
        sesoi,
        fit.n,
        fit.n_clusters,
        None,
        sizes,
        True,
        icc,
        prevalence,
    )


def _outcome_icc(rows: Sequence[ModulePairRecord]) -> float | None:
    """ICC(1) do desfecho (0/1) entre repositórios, para o n efetivo do poder."""
    if not rows:
        return None
    values = [_value(_MAIN.response, row) for row in rows]
    return reliability(values, [row.repo_id.value for row in rows]).icc


def _event_rate(rows: Sequence[ModulePairRecord]) -> float | None:
    if not rows:
        return None
    return sum(_value(_MAIN.response, row) for row in rows) / len(rows)


def _prevalence(
    pairs: Sequence[ModulePairRecord], main: Sequence[ModulePairRecord]
) -> list[list[Cell]]:
    """A guarda de viabilidade da logística (7.1): prevalência e eventos por parâmetro."""
    parameters = len(_predictors(main[:1], _MAIN)) + 1 if main else 0
    table: list[list[Cell]] = []
    for name, getter in (("churn_entre>0", _any_churn), ("churn_adicionado>0", _added)):
        rows = [row for row in pairs if getter(row) is not None and row.sar_residual is not None]
        events = sum(1 for row in rows if getter(row) == 1.0)
        rate = events / len(rows) if rows else None
        least = min(events, len(rows) - events) if rows else 0
        per_parameter = least / parameters if parameters else None
        ok = (
            rate is not None
            and _PREVALENCE_LOW <= rate <= _PREVALENCE_HIGH
            and per_parameter is not None
            and per_parameter >= _EVENTS_PER_PARAMETER
        )
        table.append(
            [name, len(rows), events, rate, per_parameter, "ok" if ok else "fora_da_faixa"]
        )
    return table


def _guard_ok(table: Sequence[Sequence[Cell]]) -> bool:
    """A guarda vale para o desfecho de C1 (``churn_entre > 0``), a primeira linha da tabela."""
    return bool(table) and table[0][-1] == "ok"


def _wild_p(context: AnalysisContext, rows: Sequence[ModulePairRecord]) -> float | None:
    """p do *wild cluster bootstrap* de escore quando há menos de 50 repositórios (7.1)."""
    clusters = {row.repo_id.value for row in rows}
    if not rows or len(clusters) >= _WILD_BELOW:
        return None
    return context.stats.wild_cluster_score_pvalue(
        [_value(_MAIN.response, row) for row in rows],
        _predictors(rows, _MAIN),
        [row.repo_id.value for row in rows],
        _EXPOSURE,
        context.settings.bootstrap_replicates,
        context.seed,
    )


def _wild_row(fit: RegressionFit, p_value: float) -> list[Cell]:
    note = "wild cluster bootstrap de escore (menos de 50 repositórios); este p entra em Holm"
    return [
        "parte_a_wild_bootstrap", _EXPOSURE, None, None, None, None, None, p_value,
        fit.n, fit.n_clusters, None, "ok", None, note, CLASS_PRINCIPAL,
    ]  # fmt: skip


def _sizes(rows: Sequence[ModulePairRecord]) -> tuple[int, ...]:
    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        counts[row.repo_id.value] += 1
    return tuple(counts.values())


def _secondary(context: AnalysisContext, pairs: Sequence[ModulePairRecord]) -> list[list[Cell]]:
    models = [
        ("parte_b_magnitude", _Spec(_log_churn, _residual)),
        ("delta_i", _Spec(lambda r: r.delta_i, _residual)),
        ("churn_total", _Spec(_log1p_total, _residual)),
        ("arestas_adicionadas_logit", _Spec(_added, _residual, "logit")),
        ("arestas_adicionadas_magnitude", _Spec(_log_added, _residual)),
    ]
    rows: list[list[Cell]] = []
    for name, spec in models:
        fit = _fit(context, _usable(pairs, spec), spec)
        rows += regression_rows(name, fit, CLASS_EXPLORATORY)
    return rows


def _robustness(
    context: AnalysisContext,
    data: StudyV13Input,
    pairs: Sequence[ModulePairRecord],
    main: Sequence[ModulePairRecord],
) -> list[list[Cell]]:
    rows: list[list[Cell]] = []

    def add(name: str, subset: Sequence[ModulePairRecord], spec: _Spec = _MAIN) -> None:
        fit = _fit(context, _usable(subset, spec), spec)
        rows.extend(regression_rows(name, fit, CLASS_EXPLORATORY, only_term=spec.name))

    add("sar_encolhido", pairs, _Spec(_any_churn, _shrunk, "logit", "sar_residual"))
    add("exposicao_defasada", _lagged(pairs))
    add("par_final_41_dias", [r for r in data.require_module_pairs() if r.pair > _NINETY_DAY_PAIRS])
    for language in sorted({row.language for row in main}, key=lambda item: item.value):
        add(f"sem_{language.value}", [r for r in pairs if r.language is not language])
    return rows


def _lagged(pairs: Sequence[ModulePairRecord]) -> list[ModulePairRecord]:
    """O churn do par ``k`` explicado pelo SAR residual do mesmo módulo na janela ``k - 1``."""
    before = {(r.repo_id, r.module, r.pair): r.sar_residual for r in pairs}
    lagged: list[ModulePairRecord] = []
    for row in pairs:
        previous = before.get((row.repo_id, row.module, row.pair - 1))
        if previous is not None:
            lagged.append(_with_residual(row, previous))
    return lagged


def _with_residual(row: ModulePairRecord, residual: float) -> ModulePairRecord:
    return replace(row, sar_residual=residual)


def _scatter(rows: Sequence[ModulePairRecord]) -> ScatterSpec:
    return ScatterSpec(
        title="SAR residual do módulo x churn entre módulos (log1p)",
        x_label="SAR residual do módulo",
        y_label="log1p(churn_entre)",
        x=tuple(_value(_residual, r) for r in rows),
        y=tuple(math.log1p(r.churn_between or 0) for r in rows),
        fit_line=True,
    )
