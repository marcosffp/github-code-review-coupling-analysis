"""Calcula a linha de ``pr_arestas`` de um PR a partir das arestas dos dois commits."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from revarq.application.pr_edge_job import PullRequestEdgeJob
from revarq.domain.errors import PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.import_edges import OutEdges
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.rules.module_set_change import modules_present
from revarq.domain.rules.pr_edge_responses import EdgeResponses, layered_responses
from revarq.ports.commit_file_lister import CommitFileLister

__all__ = ["Extracted", "PrEdgeCalculator", "Unreadable"]

_PLACES = 4
_REASON_FILES = 3


@dataclass(frozen=True, slots=True)
class Extracted:
    """Arestas de saída dos arquivos alterados do PR, por caminho, no pai e no merge."""

    before: Mapping[str, OutEdges]
    after: Mapping[str, OutEdges]


@dataclass(frozen=True, slots=True)
class Unreadable:
    """O PR não pôde ser extraído (commit ausente, história truncada, ferramenta falhou)."""

    reason: str


class PrEdgeCalculator:
    """Respostas de um PR com o layout congelado de um repositório.

    Guarda, por commit, os módulos presentes na árvore: o commit de merge de um PR costuma ser
    o pai do próximo, então cada árvore é listada e classificada uma vez só. Uma instância serve
    a um repositório e a uma thread.
    """

    def __init__(self, layout: FrozenLayout, repo_dir: Path, lister: CommitFileLister) -> None:
        self._layout = layout
        self._repo_dir = repo_dir
        self._lister = lister
        self._presence: dict[str, frozenset[str]] = {}

    def without_production_files(
        self, job: PullRequestEdgeJob, elapsed_ms: int
    ) -> PullRequestEdgeRecord:
        """PR sem arquivo de produção: respostas zero e, sem arquivo, sem mudança de módulos."""
        return self._record(job, PrEdgeStatus.NO_PRODUCTION_FILES, elapsed_ms, zero=True)

    def failure(
        self, job: PullRequestEdgeJob, reason: str, elapsed_ms: int
    ) -> PullRequestEdgeRecord:
        return self._record(job, PrEdgeStatus.FAILURE, elapsed_ms, reason=reason)

    def measure(
        self, job: PullRequestEdgeJob, extracted: Extracted, elapsed_ms: int
    ) -> PullRequestEdgeRecord:
        """Linha ``ok`` ou, se algum arquivo não pôde ser lido ou a árvore falhou, ``falha``."""
        problem = _unreadable_file(extracted)
        if problem is not None:
            return self.failure(job, problem, elapsed_ms)
        try:
            changed = self._module_set_changed(job)
        except PermanentError as error:
            return self.failure(job, f"cannot list the files of a commit: {error}", elapsed_ms)
        responses = layered_responses(
            self._layout, _edges(extracted.before), _edges(extracted.after)
        )
        unresolved = sum(len(out.unresolved) for out in extracted.after.values())
        return self._record(
            job,
            PrEdgeStatus.OK,
            elapsed_ms,
            responses=responses,
            changed=changed,
            unresolved=unresolved,
        )

    def _record(  # noqa: PLR0913 - um argumento por parte da linha
        self,
        job: PullRequestEdgeJob,
        status: PrEdgeStatus,
        elapsed_ms: int,
        *,
        reason: str | None = None,
        zero: bool = False,
        responses: EdgeResponses | None = None,
        changed: bool | None = None,
        unresolved: int | None = None,
    ) -> PullRequestEdgeRecord:
        files = len(job.files)
        counts = _counts(responses, zero=zero)
        per_file = _per_file(responses, files)
        return PullRequestEdgeRecord(
            repo_id=job.pr.repo_id,
            pr_id=job.pr.pr_id,
            status=status,
            reason=reason,
            churn_total=counts[0],
            churn_between=counts[1],
            churn_within=counts[2],
            boundary_delta=counts[3],
            churn_total_per_file=per_file[0],
            churn_between_per_file=per_file[1],
            churn_within_per_file=per_file[2],
            boundary_delta_per_file=per_file[3],
            production_files=files,
            touched_modules=job.touched_modules(self._layout),
            creates_or_removes_module=False if zero else changed,
            large=job.pr.large,
            unresolved=0 if zero else unresolved,
            elapsed_ms=elapsed_ms,
        )

    def _module_set_changed(self, job: PullRequestEdgeJob) -> bool:
        before = self._modules_at(job.parent_commit)
        after = self._modules_at(job.merge_commit)
        return before != after

    def _modules_at(self, commit: str) -> frozenset[str]:
        if commit not in self._presence:
            files = self._lister.files(self._repo_dir, commit)
            self._presence[commit] = modules_present(self._layout, files)
        return self._presence[commit]


def _edges(per_file: Mapping[str, OutEdges]) -> set[FileEdge]:
    return {edge for out in per_file.values() for edge in out.edges()}


def _counts(responses: EdgeResponses | None, *, zero: bool) -> tuple[int | None, ...]:
    if zero:
        return (0, 0, 0, 0)
    if responses is None:
        return (None, None, None, None)
    return (responses.total, responses.between, responses.within, responses.boundary_delta)


def _per_file(responses: EdgeResponses | None, files: int) -> tuple[float | None, ...]:
    if responses is None or files == 0:
        return (None, None, None, None)
    values = (responses.total, responses.between, responses.within, responses.boundary_delta)
    return tuple(round(value / files, _PLACES) for value in values)


def _unreadable_file(extracted: Extracted) -> str | None:
    problems = [
        f"{side} commit: {path}: {out.error}"
        for side, per_file in (("parent", extracted.before), ("merge", extracted.after))
        for path, out in sorted(per_file.items())
        if out.error is not None
    ]
    if not problems:
        return None
    shown = "; ".join(problems[:_REASON_FILES])
    more = f" (and {len(problems) - _REASON_FILES} more)" if len(problems) > _REASON_FILES else ""
    return f"cannot read a changed file at the {shown}{more}"
