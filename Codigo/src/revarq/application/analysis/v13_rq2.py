"""RQ2 (exploratória), documento v1.3 7.1: SAR encolhido do módulo contra a instabilidade ``I``,
e a evolução descritiva de ``E_k`` (Mann-Kendall por repositório, com BH).

Por repositório com 8 ou mais módulos válidos (SAR encolhido do período inteiro e ``I`` do snapshot
final definidos), Spearman entre os dois; depois a meta-análise de efeitos aleatórios
(DerSimonian-Laird, z de Fisher, pesos ``n - 3``) com ``I²`` e um estrato por linguagem.
Sensibilidades: a fronteira ``b`` no lugar de ``I``; e o Spearman **parcial** controlando
``log(arquivos do módulo)`` e ``log(nº de PRs do módulo)`` (o tamanho e a atividade do módulo
puxam ``I`` e a média do SAR ao mesmo tempo), pela fórmula recursiva sobre os rhos de Spearman.
"""

import math
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY
from revarq.domain.inference.confirmatory import benjamini_hochberg
from revarq.domain.inference.meta_analysis import pool_correlations
from revarq.domain.models.study_metrics_records import ModuleTotalRecord
from revarq.domain.models.study_v13_input import StudyV13Input
from revarq.ports.analysis_sink import AnalysisSink, Cell
from revarq.ports.statistical_tests import Correlation

__all__ = ["analyze_rq2_v13"]

MIN_MODULES: Final = 8
REPOSITORY_HEADER = ("medida", "repo_id", "linguagem", "n_modulos", "rho", "p", "classe")
META_HEADER = (
    "medida",
    "escopo",
    "n_repositorios",
    "rho",
    "ic95_baixo",
    "ic95_alto",
    "p",
    "tau2",
    "i2",
    "classe",
)

TREND_HEADER = ("repo_id", "linguagem", "n_snapshots", "tau", "p", "q_bh", "classe")
_MIN_SNAPSHOTS = 8

type _Outcome = Callable[[ModuleTotalRecord], float | None]


@dataclass(frozen=True, slots=True)
class _Row:
    repo: str
    language: str
    n: int
    rho: float


def analyze_rq2_v13(data: StudyV13Input, context: AnalysisContext, sink: AnalysisSink) -> None:
    """Grava ``rq2_v13_por_repositorio`` e ``rq2_v13_meta``."""
    modules = data.require_module_totals()
    measures: list[tuple[str, _Outcome, bool]] = [
        ("instabilidade_i", lambda m: m.instability, False),
        ("fronteira_b", lambda m: None if m.boundary is None else float(m.boundary), False),
        ("instabilidade_i_parcial", lambda m: m.instability, True),
    ]
    per_repo: list[list[Cell]] = []
    meta: list[list[Cell]] = []
    for name, outcome, partial in measures:
        rows, table = _per_repository(context, name, modules, outcome, partial=partial)
        per_repo += table
        meta += _meta(name, rows)
    sink.table("rq2_v13_evolucao_e_k", TREND_HEADER, _evolution(context, data))
    sink.table("rq2_v13_por_repositorio", REPOSITORY_HEADER, per_repo)
    sink.table("rq2_v13_meta", META_HEADER, meta)


def _per_repository(
    context: AnalysisContext,
    name: str,
    modules: Sequence[ModuleTotalRecord],
    outcome: _Outcome,
    *,
    partial: bool = False,
) -> tuple[list[_Row], list[list[Cell]]]:
    by_repo: dict[str, list[ModuleTotalRecord]] = defaultdict(list)
    for module in modules:
        usable = module.sar_shrunk is not None and outcome(module) is not None
        if partial:
            usable = usable and bool(module.files) and bool(module.prs)
        if usable:
            by_repo[module.repo_id.value].append(module)
    rows: list[_Row] = []
    table: list[list[Cell]] = []
    for repo in sorted(by_repo):
        group = by_repo[repo]
        if len(group) < MIN_MODULES:
            continue
        xs = [m.sar_shrunk for m in group if m.sar_shrunk is not None]
        ys = [v for m in group if (v := outcome(m)) is not None]
        correlation = (
            _partial(context, xs, ys, group) if partial else context.stats.spearman(xs, ys)
        )
        language = group[0].language.value
        table.append(
            [
                name,
                repo,
                language,
                len(group),
                correlation.rho,
                correlation.p_value,
                CLASS_EXPLORATORY,
            ]
        )
        if correlation.rho is not None:
            rows.append(_Row(repo, language, len(group), correlation.rho))
    return rows, table


def _evolution(context: AnalysisContext, data: StudyV13Input) -> list[list[Cell]]:
    """RQ2-D, descritiva: Mann-Kendall de ``E_k`` (arestas entre módulos, ``S_0`` a ``S_13``) por
    repositório elegível à RQ4 com ao menos 8 snapshots válidos, com q de Benjamini-Hochberg. É o
    retrato da evolução do acoplamento que dá o contexto da RQ4; não testa hipótese."""
    series: dict[str, list[float | None]] = defaultdict(list)
    language: dict[str, str] = {}
    windows = (row for row in data.repository_windows if row.eligible_rq4)
    for row in sorted(windows, key=lambda r: (r.repo_id.value, r.window)):
        values = series[row.repo_id.value]
        if not values:  # E_0 entra uma vez por repositório, antes de E_1
            values.append(None if row.edges_start is None else float(row.edges_start))
        values.append(None if row.edges is None else float(row.edges))
        language[row.repo_id.value] = row.language.value
    found = [
        (repo, sum(v is not None for v in values), context.stats.trend(values))
        for repo, values in sorted(series.items())
        if sum(v is not None for v in values) >= _MIN_SNAPSHOTS
    ]
    defined = [i for i, (_, _, trend) in enumerate(found) if trend.p_value is not None]
    q = dict(
        zip(
            defined,
            benjamini_hochberg([float(found[i][2].p_value or 0.0) for i in defined]),
            strict=True,
        )
    )
    return [
        [repo, language[repo], n, trend.tau, trend.p_value, q.get(i), CLASS_EXPLORATORY]
        for i, (repo, n, trend) in enumerate(found)
    ]


def _partial(
    context: AnalysisContext,
    xs: Sequence[float],
    ys: Sequence[float],
    group: Sequence[ModuleTotalRecord],
) -> Correlation:
    """Spearman parcial de ``xs`` e ``ys`` dados ``log(arquivos)`` e ``log(PRs)``; sem p."""
    controls = [
        [math.log(m.files or 1) for m in group],
        [math.log(m.prs or 1) for m in group],
    ]
    rho = _partial_rho(context, xs, ys, controls)
    return Correlation(rho, None, max(len(xs) - len(controls), 0))


def _partial_rho(
    context: AnalysisContext,
    xs: Sequence[float],
    ys: Sequence[float],
    controls: Sequence[Sequence[float]],
) -> float | None:
    """Correlação parcial recursiva: ``(r_xy - r_xz r_yz) / sqrt((1 - r_xz²)(1 - r_yz²))``."""
    if not controls:
        return context.stats.spearman(xs, ys).rho
    *rest, last = controls
    r_xy = _partial_rho(context, xs, ys, rest)
    r_xz = _partial_rho(context, xs, last, rest)
    r_yz = _partial_rho(context, ys, last, rest)
    if None in (r_xy, r_xz, r_yz):
        return None
    assert r_xy is not None
    assert r_xz is not None
    assert r_yz is not None
    denominator = (1 - r_xz**2) * (1 - r_yz**2)
    if denominator <= 0:
        return None
    return max(-1.0, min(1.0, (r_xy - r_xz * r_yz) / math.sqrt(denominator)))


def _meta(name: str, rows: Sequence[_Row]) -> list[list[Cell]]:
    scopes: list[tuple[str, list[_Row]]] = [("geral", list(rows))]
    scopes += [
        (lang, [r for r in rows if r.language == lang])
        for lang in sorted({r.language for r in rows})
    ]
    table: list[list[Cell]] = []
    for scope, subset in scopes:
        pooled = pool_correlations([r.rho for r in subset], [r.n for r in subset])
        if pooled is None:
            table.append(
                [name, scope, len(subset), None, None, None, None, None, None, CLASS_EXPLORATORY]
            )
        else:
            table.append(
                [
                    name, scope, pooled.studies, pooled.rho, pooled.ci_low, pooled.ci_high,
                    pooled.p_value, pooled.tau2, pooled.i2, CLASS_EXPLORATORY,
                ]
            )  # fmt: skip
    return table
