"""Critérios T7, T6, A1, A2, A3, S1 e S2 como funções puras sobre valores já medidos.

Valor ``None`` significa que a medida não pôde ser feita; o chamador diz se foi falha técnica
(``failed=True``) ou ausência de dado (``INDETERMINADO``). Nada aqui chama a rede.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime

from revarq.domain.funnel.states import CriterionOutcome, CriterionState, Rq
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.study.calendar import STUDY_CALENDAR

__all__ = [
    "ExtractionCoverage",
    "evaluate_a1",
    "evaluate_a2",
    "evaluate_a3",
    "evaluate_s1",
    "evaluate_s2",
    "evaluate_t1",
    "evaluate_t2",
    "evaluate_t5",
    "evaluate_t6",
    "evaluate_t7",
]


def _unmeasured(code: str, failed: bool, what: str) -> CriterionOutcome:
    state = CriterionState.FALHA if failed else CriterionState.INDETERMINADO
    return CriterionOutcome(code, state, f"{what} not measured", None, None)


def _compare(
    code: str, name: str, value: float, minimum: float, *, exact: float | None = None
) -> CriterionOutcome:
    """``exact`` é a razão sem arredondar: o limiar vale sobre ela, o texto mostra ``value``."""
    ok = (value if exact is None else exact) >= minimum
    state = CriterionState.PASSA if ok else CriterionState.REPROVA
    sign = ">=" if ok else "<"
    return CriterionOutcome(
        code, state, f"{name}={value} {sign} {minimum}", str(value), f">= {minimum}"
    )


def evaluate_t6(
    merged_prs: int | None, thresholds: FunnelV13Thresholds, *, failed: bool = False
) -> CriterionOutcome:
    """T6: PRs mesclados na janela (denominador, nunca revisados). Falha da busca → ``FALHA``."""
    if merged_prs is None:
        return _unmeasured("T6", failed, "merged_prs")
    return _compare("T6", "merged_prs", merged_prs, thresholds.min_merged_prs)


def evaluate_a1(
    rq: Rq, human_prs: int | None, thresholds: FunnelV13Thresholds, *, failed: bool = False
) -> CriterionOutcome:
    """A1: RQ1 exige 20 PRs de autor humano; RQ2 a RQ4, 30."""
    if human_prs is None:
        return _unmeasured("A1", failed, "human_prs")
    minimum = thresholds.min_human_prs_rq1 if rq is Rq.RQ1 else thresholds.min_human_prs_structural
    return _compare("A1", "human_prs", human_prs, minimum)


def evaluate_a2(
    valid_pairs: int | None, thresholds: FunnelV13Thresholds, *, failed: bool = False
) -> CriterionOutcome:
    """A2 (só RQ4): ao menos ``k_min`` pares (x_k, g_k+1) válidos."""
    if valid_pairs is None:
        return _unmeasured("A2", failed, "valid_pairs")
    return _compare("A2", "valid_pairs", valid_pairs, thresholds.k_min)


def evaluate_a3(
    readable_prs: int | None,
    total_prs: int | None,
    thresholds: FunnelV13Thresholds,
    *,
    failed: bool = False,
) -> CriterionOutcome:
    """A3: >= 95% dos PRs legíveis, **depois** do reparo. Sem PRs, não é mensurável."""
    if readable_prs is None or total_prs is None or total_prs == 0:
        return _unmeasured("A3", failed, "readable_pr_ratio")
    exact = readable_prs / total_prs  # 94,996% não vira 95% por arredondamento
    return _compare(
        "A3", "readable_pr_ratio", round(exact, 4), thresholds.min_readable_pr_ratio, exact=exact
    )


def evaluate_s1(
    rq: Rq,
    modules: int | None,
    cross_edges: int | None,
    thresholds: FunnelV13Thresholds,
    *,
    failed: bool = False,
) -> CriterionOutcome:
    """S1 no snapshot final. RQ2: módulos com ``I`` definido. RQ3/RQ4: módulos e arestas."""
    if modules is None:
        return _unmeasured("S1", failed, "modules")
    if rq is Rq.RQ2:
        return _compare("S1", "modules_with_i", modules, thresholds.min_modules_rq2)
    modules_ok = _compare("S1", "modules", modules, thresholds.min_modules_rq3_rq4)
    if modules_ok.state is CriterionState.REPROVA:
        return modules_ok
    if cross_edges is None:
        return _unmeasured("S1", failed, "cross_edges")
    return _compare("S1", "cross_edges", cross_edges, thresholds.min_cross_edges_rq3_rq4)


@dataclass(frozen=True, slots=True)
class ExtractionCoverage:
    """Cobertura do extrator no snapshot final; ``None`` = não medido."""

    production_files: int | None
    parsed_files: int | None
    edges: int | None
    unresolved_edges: int | None


def _unresolved_ratio(coverage: ExtractionCoverage) -> float:
    """Não resolvidos sobre arestas. Sem aresta nenhuma e com não resolvidos, a razão é infinita
    (reprova); sem aresta e sem não resolvidos, é zero."""
    unresolved = coverage.unresolved_edges or 0
    if not coverage.edges:
        return 0.0 if unresolved == 0 else float("inf")
    return unresolved / coverage.edges


def evaluate_s2(
    coverage: ExtractionCoverage, thresholds: FunnelV13Thresholds, *, failed: bool = False
) -> CriterionOutcome:
    """S2: parse >= 90% **e** arestas não resolvidas <= 50%. Extrator quebrado → ``FALHA``."""
    if failed or coverage.production_files is None or coverage.parsed_files is None:
        return _unmeasured("S2", failed, "parse coverage")
    if coverage.production_files == 0:
        return _unmeasured("S2", False, "production files")
    exact_parsed = coverage.parsed_files / coverage.production_files
    parsed = round(exact_parsed, 4)
    unresolved = _unresolved_ratio(coverage)
    min_parsed, max_unresolved = thresholds.min_parsed_ratio, thresholds.max_unresolved_edge_ratio
    shown = unresolved if unresolved == float("inf") else round(unresolved, 4)
    detail = f"parsed={parsed} (>= {min_parsed}), unresolved={shown} (<= {max_unresolved})"
    ok = exact_parsed >= min_parsed and unresolved <= max_unresolved
    state = CriterionState.PASSA if ok else CriterionState.REPROVA
    return CriterionOutcome("S2", state, detail, f"{parsed}/{shown}", None)


def evaluate_t1(*, is_fork: bool, is_mirror: bool, unavailable: bool = False) -> CriterionOutcome:
    """T1: fork, espelho e indisponível reprovam; arquivado e template só são gravados."""
    for name, raised in (("unavailable", unavailable), ("fork", is_fork), ("mirror", is_mirror)):
        if raised:
            return CriterionOutcome("T1", CriterionState.REPROVA, f"repository is {name}", name)
    return CriterionOutcome("T1", CriterionState.PASSA, "not fork, mirror or unavailable", "none")


def evaluate_t2(primary_language: str | None) -> CriterionOutcome:
    """T2: linguagem primária TypeScript ou Python."""
    shown = primary_language or "none"
    ok = shown.lower() in {"typescript", "python"}
    state = CriterionState.PASSA if ok else CriterionState.REPROVA
    return CriterionOutcome("T2", state, f"primary_language={shown}", shown, "typescript|python")


def evaluate_t5(pushed_at: datetime, thresholds: FunnelV13Thresholds) -> CriterionOutcome:
    """T5: atalho derivado de T6, ``pushed_at >= 2023-07-01``."""
    day = pushed_at.astimezone(UTC).date()  # a data é em UTC, qualquer que seja o fuso recebido
    ok = day >= thresholds.pushed_since
    state = CriterionState.PASSA if ok else CriterionState.REPROVA
    sign = ">=" if ok else "<"
    detail = f"pushed_at={day} {sign} {thresholds.pushed_since}"
    return CriterionOutcome("T5", state, detail, str(day), f">= {thresholds.pushed_since}")


def _years_before(day: date, years: int) -> date:
    """``day`` menos ``years`` anos de calendário; 29 de fevereiro cai em 28 de fevereiro."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


def evaluate_t7(
    created_at: datetime | None, thresholds: FunnelV13Thresholds, *, reference: date | None = None
) -> CriterionOutcome:
    """T7: idade mínima. ``created_at`` (em UTC) deve ser no máximo ``reference`` menos 2 anos.

    ``reference`` é o dia do corte *as-of* do estudo (2026-10-24, o ``cutoff`` do calendário), nunca
    a data de execução. Exatamente dois anos passa. Não há corte de criação mais antigo: criados
    antes de 2022 também passam. Sem data de criação o critério fica ``INDETERMINADO``.
    """
    if created_at is None:
        return _unmeasured("T7", False, "created_at")
    day = created_at.astimezone(UTC).date()
    limit = _years_before(reference or STUDY_CALENDAR.cutoff.date(), thresholds.min_age_years)
    ok = day <= limit
    state = CriterionState.PASSA if ok else CriterionState.REPROVA
    sign = "<=" if ok else ">"
    return CriterionOutcome(
        "T7", state, f"created_at={day} {sign} {limit}", str(day), f"<= {limit}"
    )
