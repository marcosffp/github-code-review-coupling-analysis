"""``metricas_release`` (seção 3.8): ASI, ΔI e SAR médio do período por release."""

from collections import defaultdict
from collections.abc import Sequence

from revarq.application.release_lookup import ReleaseLookup
from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.delta_metrics import release_deltas
from revarq.domain.metrics.statistics import mean_or_none
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["release_metrics"]

type _ReleaseKey = tuple[str, int]

_HINT = "; run revarq-validate"


def release_metrics(
    couplings: Sequence[CouplingRecord],
    prs_metrics: Sequence[PullRequestMetricsRecord],
    prs: Sequence[PullRequestRecord],
    releases: Sequence[ReleaseRecord],
) -> tuple[ReleaseMetricsRecord, ...]:
    """Calcula as métricas de cada release, ordenadas por repositório e índice.

    ``asi`` é a média de ``i`` dos módulos com ``i``. ``delta_i_release`` é a
    diferença para a release anterior. ``sar_medio_periodo`` é a média do SAR dos
    PRs da janela que fecha na release. R0 não tem os dois últimos.
    """
    lookup = ReleaseLookup(releases)
    repos = sorted({release.repo_id for release in releases}, key=lambda repo: repo.value)
    known = {_release_key(release) for release in releases}
    instabilities = _instabilities(couplings, known)
    sars = _sars_by_release(prs, prs_metrics, known)
    return tuple(
        record for repo in repos for record in _repo_records(repo, lookup, instabilities, sars)
    )


def _release_key(release: ReleaseRecord) -> _ReleaseKey:
    return (release.repo_id.value, release.release_index.position)


def _repo_records(
    repo: RepoId,
    lookup: ReleaseLookup,
    instabilities: dict[_ReleaseKey, list[float | None]],
    sars: dict[_ReleaseKey, list[float]],
) -> list[ReleaseMetricsRecord]:
    ordered = lookup.of(repo)
    keys = [_release_key(release) for release in ordered]
    asis = [mean_or_none(instabilities.get(key, [])) for key in keys]
    deltas = release_deltas(asis)
    return [
        ReleaseMetricsRecord(
            repo_id=release.repo_id,
            release_index=release.release_index,
            asi=asi,
            delta_i_release=delta,
            mean_sar_period=_period_sar(key, sars),
        )
        for release, key, asi, delta in zip(ordered, keys, asis, deltas, strict=True)
    ]


def _period_sar(key: _ReleaseKey, sars: dict[_ReleaseKey, list[float]]) -> float | None:
    if key[1] == 0:
        return None
    return mean_or_none(sars.get(key, []))


def _instabilities(
    couplings: Sequence[CouplingRecord], known: set[_ReleaseKey]
) -> dict[_ReleaseKey, list[float | None]]:
    grouped: defaultdict[_ReleaseKey, list[float | None]] = defaultdict(list)
    for record in couplings:
        key = (record.repo_id.value, record.release_index.position)
        if key not in known:
            raise ContractViolation(
                f"coupling of unknown release: {record.repo_id} {record.release_index}{_HINT}"
            )
        grouped[key].append(record.instability)
    return dict(grouped)


def _sars_by_release(
    prs: Sequence[PullRequestRecord],
    prs_metrics: Sequence[PullRequestMetricsRecord],
    known: set[_ReleaseKey],
) -> dict[_ReleaseKey, list[float]]:
    sar_of = {(m.repo_id.value, m.pr_id): m.review_activity_score for m in prs_metrics}
    grouped: defaultdict[_ReleaseKey, list[float]] = defaultdict(list)
    for pr in prs:
        if pr.production_files < 1:
            continue  # sem DR nem AR definidos, o PR não tem SAR (veja pull_request_metrics)
        sar = sar_of.get((pr.repo_id.value, pr.pr_id))
        if sar is None:
            raise ContractViolation(f"no metrics for pull request {pr.repo_id}#{pr.pr_id}{_HINT}")
        if pr.window is None:
            continue  # PR só da grade fixa: não pertence a nenhuma janela por release
        key = (pr.repo_id.value, pr.window.closing_release.position)
        if key not in known:
            raise ContractViolation(
                f"pull request {pr.repo_id}#{pr.pr_id} is in a window without release{_HINT}"
            )
        grouped[key].append(sar)
    return dict(grouped)
