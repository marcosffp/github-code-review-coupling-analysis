"""RQ1 (exploratória), documento v1.3 7.1: DR, TI, AR e NR contra as características.

Parte descritiva (RQ1-D): a distribuição de DR, TI, AR e NR entre os repositórios e a fração de
PRs humanos sem revisão (``1 - DR``), por repositório e agregada. Parte de associação (RQ1-A):
Spearman entre cada métrica e ``log(linhas de produção)``, ``log(autores de PR)``, idade em anos,
linguagem (indicadora TypeScript) e presença de CI. Com a indicadora, o Spearman é a correlação por
postos entre a métrica e o grupo, a mesma informação do Mann-Whitney (o p é o do Spearman,
aproximado). ``NR`` cresce com o nº de PRs por construção, então entra também ``nr_por_100_prs``.
O IC é um *bootstrap* de repositórios, que são a unidade. Nada aqui é confirmatório: o p vem com
``q_bh`` (Benjamini-Hochberg dentro de cada conjunto). Sensibilidade: só repositórios com 30 ou
mais PRs humanos.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.study_scopes import CLASS_EXPLORATORY
from revarq.domain.inference.confirmatory import benjamini_hochberg
from revarq.domain.models.language import Language
from revarq.domain.models.study_metrics_records import RepositoryReviewRecord
from revarq.domain.models.study_v13_input import StudyV13Input
from revarq.ports.analysis_sink import AnalysisSink, Cell

__all__ = ["analyze_rq1_v13"]

_STRUCTURAL_MIN_HUMANS: Final = 30
ASSOCIATION_HEADER = (
    "conjunto",
    "metrica",
    "caracteristica",
    "n",
    "rho",
    "p",
    "bootstrap_ic_baixo",
    "bootstrap_ic_alto",
    "bootstrap_status",
    "q_bh",
    "classe",
)
DESCRIPTIVE_HEADER = ("escopo", "metrica", "n", "media", "mediana", "q1", "q3", "classe")

type _Getter = Callable[[RepositoryReviewRecord], float | None]


def _log(value: int | None) -> float | None:
    return None if value is None or value <= 0 else math.log(value)


@dataclass(frozen=True, slots=True)
class _Named:
    name: str
    value: _Getter


_METRICS: Final = (
    _Named("dr", lambda r: r.dr),
    _Named("ti_horas", lambda r: r.ti_hours),
    _Named("ar", lambda r: r.ar),
    _Named("nr", lambda r: float(r.nr)),
    _Named("nr_por_100_prs", lambda r: 100 * r.nr / r.human_prs if r.human_prs else None),
)
_CHARACTERISTICS: Final = (
    _Named("log_linhas_producao", lambda r: _log(r.production_loc)),
    _Named("log_autores_prs", lambda r: _log(r.contributors)),
    _Named("idade_anos", lambda r: r.age_years),
    _Named("typescript", lambda r: float(r.language is Language.TYPESCRIPT)),
    _Named("tem_ci", lambda r: None if r.has_ci is None else float(r.has_ci)),
)


def analyze_rq1_v13(data: StudyV13Input, context: AnalysisContext, sink: AnalysisSink) -> None:
    """Grava ``rq1_v13_descritivas`` e ``rq1_v13_associacoes``."""
    rows = data.require_repositories()
    sink.table("rq1_v13_descritivas", DESCRIPTIVE_HEADER, _descriptives(context, rows))
    sets = [
        ("principal", rows),
        ("a1_30", [r for r in rows if r.human_prs >= _STRUCTURAL_MIN_HUMANS]),
    ]
    table: list[list[Cell]] = []
    for name, subset in sets:
        table += _with_q(_associations(context, name, subset))
    sink.table("rq1_v13_associacoes", ASSOCIATION_HEADER, table)


def _with_q(rows: list[list[Cell]]) -> list[list[Cell]]:
    """Insere ``q_bh`` (antes de ``classe``): BH sobre os p do conjunto, ``None`` sem p."""
    index = ASSOCIATION_HEADER.index("p")
    defined = [i for i, row in enumerate(rows) if isinstance(row[index], float)]
    q = benjamini_hochberg([float(rows[i][index]) for i in defined])  # type: ignore[arg-type]
    by_row = dict(zip(defined, q, strict=True))
    return [[*row[:-1], by_row.get(i), row[-1]] for i, row in enumerate(rows)]


def _descriptives(
    context: AnalysisContext, rows: Sequence[RepositoryReviewRecord]
) -> list[list[Cell]]:
    scopes: list[tuple[str, list[RepositoryReviewRecord]]] = [("geral", list(rows))]
    for language in sorted({r.language for r in rows}, key=lambda item: item.value):
        scopes.append((language.value, [r for r in rows if r.language is language]))
    table: list[list[Cell]] = []
    for scope, subset in scopes:
        for metric in _METRICS:
            values = [v for r in subset if (v := metric.value(r)) is not None]
            d = context.stats.descriptives(values)
            table.append([scope, metric.name, d.n, d.mean, d.median, d.q1, d.q3, CLASS_EXPLORATORY])
        table += _unreviewed(scope, subset)
    return table


def _unreviewed(scope: str, rows: Sequence[RepositoryReviewRecord]) -> list[list[Cell]]:
    """RQ1-D: a fração de PRs humanos sem revisão (``1 - DR``), por repositório e agregada."""
    shares = sorted(1 - r.dr for r in rows if r.dr is not None)
    humans = sum(r.human_prs for r in rows)
    pooled = 1 - sum(r.reviewed_prs for r in rows) / humans if humans else None
    n = len(shares)
    quartile = (lambda q: shares[min(n - 1, int(q * n))]) if n else (lambda q: None)
    return [
        [scope, "sem_revisao_por_repo", n, sum(shares) / n if n else None, quartile(0.5),
         quartile(0.25), quartile(0.75), CLASS_EXPLORATORY],
        [scope, "sem_revisao_agregada", len(rows), pooled, None, None, None, CLASS_EXPLORATORY],
    ]  # fmt: skip


def _associations(
    context: AnalysisContext, label: str, rows: Sequence[RepositoryReviewRecord]
) -> list[list[Cell]]:
    table: list[list[Cell]] = []
    for metric in _METRICS:
        for trait in _CHARACTERISTICS:
            pairs = [
                (x, y)
                for r in rows
                if (x := trait.value(r)) is not None and (y := metric.value(r)) is not None
            ]
            table.append(_row(context, label, metric.name, trait.name, pairs))
    return table


def _row(
    context: AnalysisContext,
    label: str,
    metric: str,
    trait: str,
    pairs: Sequence[tuple[float, float]],
) -> list[Cell]:
    correlation = context.stats.spearman([x for x, _ in pairs], [y for _, y in pairs])
    # cada repositório é um agrupamento de uma linha: o bootstrap reamostra repositórios inteiros
    by_repo = {str(index): [pair] for index, pair in enumerate(pairs)}

    def statistic(sample: Sequence[tuple[float, float]]) -> float | None:
        return context.stats.spearman([x for x, _ in sample], [y for _, y in sample]).rho

    boot = context.stats.bootstrap_clusters(
        by_repo, statistic, n=context.settings.bootstrap_replicates, seed=context.seed
    )
    return [
        label,
        metric,
        trait,
        correlation.n,
        correlation.rho,
        correlation.p_value,
        boot.ci_low,
        boot.ci_high,
        boot.status,
        CLASS_EXPLORATORY,
    ]
