"""``metricas_pr`` (seção 3.8): DR, TI, AR, SAR, proporção de módulos e ΔI por PR."""

from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.review_activity_scorer import ReviewActivityInputs, ReviewActivityScorer
from revarq.domain.metrics.review_metrics import iteration_rate, relative_coverage, review_density
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_record import PullRequestRecord

__all__ = ["pull_request_metrics"]

type _PullRequestKey = tuple[str, int]

_VALIDATE_HINT = "; run revarq-validate"


@dataclass(frozen=True, slots=True)
class _Measures:
    """Métricas de revisão de um PR, antes da normalização do SAR."""

    pull_request: PullRequestRecord
    inputs: ReviewActivityInputs


def pull_request_metrics(
    prs: Sequence[PullRequestRecord], deltas: Sequence[DeltaRecord]
) -> tuple[PullRequestMetricsRecord, ...]:
    """Calcula as métricas de cada PR, ordenadas por ``repo_id`` e ``pr_id``.

    A normalização do SAR é ajustada sobre todos os PRs com arquivo de produção. Um PR sem
    nenhum (o censo traz todos) não tem DR nem AR definidos e fica sem métrica; a população
    analítica definitiva é escolhida depois, no cálculo. ``delta_i`` e ``delta_relativo`` só
    existem para os PRs com ΔI de ``status=ok``.
    """
    ordered = sorted((pr for pr in prs if pr.production_files >= 1), key=_key)
    if not ordered:
        return ()
    ok_deltas = _ok_deltas(ordered, deltas)
    measures = [_measures(pr) for pr in ordered]
    scorer = ReviewActivityScorer.fit([measure.inputs for measure in measures])
    return tuple(
        _record(measure, scorer, ok_deltas.get(_key(measure.pull_request))) for measure in measures
    )


def _key(pr: PullRequestRecord | DeltaRecord) -> _PullRequestKey:
    return (pr.repo_id.value, pr.pr_id)


def _measures(pr: PullRequestRecord) -> _Measures:
    inputs = ReviewActivityInputs(
        review_density=review_density(pr.comment_count, pr.production_files),
        iteration_rate=iteration_rate(pr.iteration_count, pr.merge_time_hours),
        relative_coverage=relative_coverage(pr.discussed_files, pr.production_files),
        reviewer_count=pr.reviewer_count,
    )
    return _Measures(pr, inputs)


def _record(
    measure: _Measures, scorer: ReviewActivityScorer, delta: DeltaRecord | None
) -> PullRequestMetricsRecord:
    pr = measure.pull_request
    return PullRequestMetricsRecord(
        repo_id=pr.repo_id,
        pr_id=pr.pr_id,
        review_density=measure.inputs.review_density,
        iteration_rate=measure.inputs.iteration_rate,
        relative_coverage=measure.inputs.relative_coverage,
        review_activity_score=scorer.score(measure.inputs),
        changed_lines=pr.changed_lines,
        modules_ratio=_modules_ratio(pr),
        pr_type=pr.pr_type,
        delta_i=None if delta is None else delta.delta_i,
        delta_relative=None if delta is None else delta.delta_relative,
    )


def _modules_ratio(pr: PullRequestRecord) -> float:
    if pr.total_modules < 1:
        raise ContractViolation(
            f"PR {pr.repo_id}#{pr.pr_id}: total_modules must be >= 1{_VALIDATE_HINT}"
        )
    return pr.touched_module_count / pr.total_modules


def _ok_deltas(
    prs: Sequence[PullRequestRecord], deltas: Sequence[DeltaRecord]
) -> dict[_PullRequestKey, DeltaRecord]:
    known = {_key(pr) for pr in prs}
    by_key: dict[_PullRequestKey, DeltaRecord] = {}
    for delta in deltas:
        key = _key(delta)
        if key not in known:
            raise ContractViolation(
                f"delta for unknown pull request {delta.repo_id}#{delta.pr_id}{_VALIDATE_HINT}"
            )
        if key in by_key:
            raise ContractViolation(
                f"delta repeated for {delta.repo_id}#{delta.pr_id}{_VALIDATE_HINT}"
            )
        by_key[key] = delta
    return {key: delta for key, delta in by_key.items() if delta.status is CalculationStatus.OK}
