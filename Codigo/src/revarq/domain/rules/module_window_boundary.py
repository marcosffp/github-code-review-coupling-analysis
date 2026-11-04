"""Fronteira por módulo e janela (protocolo 6.3, RQ4): função pura sobre os registros."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Final

from revarq.domain.errors import ContractViolation
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord

__all__ = ["WindowSnapshot", "module_window_rows"]

_PLACES: Final = 4
_GROWTH_DAYS: Final = 30
_ONE_DAY: Final = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class WindowSnapshot:
    """Uma janela com snapshot extraído: o fim dela e os arquivos de cada módulo do layout."""

    window: int
    ended_at: datetime
    file_counts: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class _Growth:
    previous: WindowSnapshot
    previous_boundary: int
    boundary: int

    def values(self, ended_at: datetime) -> tuple[float | None, int, float]:
        """Crescimento relativo (vazio se ``b`` anterior é 0), absoluto e por 30 dias."""
        absolute = self.boundary - self.previous_boundary
        days = (ended_at - self.previous.ended_at) / _ONE_DAY
        relative = None if self.previous_boundary == 0 else absolute / self.previous_boundary
        return (
            None if relative is None else round(relative, _PLACES),
            absolute,
            round(absolute / days * _GROWTH_DAYS, _PLACES),
        )


def module_window_rows(  # noqa: PLR0913 - os seis conjuntos de registros que a medida cruza
    repo: RepoId,
    modules: Iterable[str],
    snapshots: Sequence[WindowSnapshot],
    edges: Iterable[SnapshotEdgeRecord],
    *,
    pull_requests: Iterable[PullRequestRecord],
    pr_edges: Iterable[PullRequestEdgeRecord],
    pr_window_offset: int = 0,
) -> tuple[ModuleWindowRecord, ...]:
    """Uma linha por módulo do layout e por janela com snapshot, ordenadas por módulo e janela.

    ``b`` de um módulo numa janela é o número de arestas ``entre`` do snapshot que entram ou
    saem dele. Cada aresta (par de arquivos) conta uma vez: 1 para o módulo de origem e 1 para
    o de destino. Arestas ``intra`` e ``ignorada`` não contam, e arestas de uma janela sem
    snapshot extraído são ignoradas. O ``b`` anterior é o da janela anterior **com snapshot**
    (janelas sem snapshot são puladas); o crescimento relativo e o absoluto cobrem então o
    intervalo inteiro, e o crescimento por 30 dias o divide pelos dias entre os dois fins de
    janela. Os valores são brutos: sem winsorização e sem mínimo de PRs (Plano 11).

    Na grade antiga a janela do snapshot é a janela dos PRs. No calendário do documento v1.3 o
    snapshot ``w`` é o ``S_{w-1}``, o fim da janela de PRs ``w - 1``: com ``pr_window_offset = 1`` a
    linha do snapshot ``w`` conta os PRs da janela ``w - 1`` (o ``S_0`` não tem PRs antes dele).
    """
    names = sorted(set(modules))
    ordered = _ordered(snapshots)
    tallies = _Tallies(
        _boundary_counts(edges, {snapshot.window for snapshot in ordered}, set(names)),
        _PullRequestCounts(repo, pull_requests, pr_edges),
        pr_window_offset,
    )
    rows = [
        _row(repo, name, snapshot, previous, tallies)
        for name in names
        for previous, snapshot in zip((None, *ordered), ordered, strict=False)
    ]
    return tuple(rows)


def _ordered(snapshots: Sequence[WindowSnapshot]) -> list[WindowSnapshot]:
    ordered = sorted(snapshots, key=lambda snapshot: snapshot.window)
    for before, after in pairwise(ordered):
        if before.window == after.window:
            raise ContractViolation(f"window {after.window} has a snapshot twice")
        if after.ended_at <= before.ended_at:
            raise ContractViolation(
                f"the end of window {after.window} is not after the end of window {before.window}"
            )
    return ordered


def _boundary_counts(
    edges: Iterable[SnapshotEdgeRecord], windows: set[int], modules: set[str]
) -> Counter[tuple[int, str]]:
    counts: Counter[tuple[int, str]] = Counter()
    for edge in edges:
        if edge.kind is not SnapshotEdgeKind.BETWEEN or edge.window not in windows:
            continue
        for module in (edge.source_module, edge.target_module):
            if module not in modules:
                where = f"{edge.source_file} -> {edge.target_file}"
                raise ContractViolation(f"{where}: module {module!r} is not in the layout")
            counts[(edge.window, str(module))] += 1
    return counts


def _row(
    repo: RepoId,
    module: str,
    snapshot: WindowSnapshot,
    previous: WindowSnapshot | None,
    tallies: "_Tallies",
) -> ModuleWindowRecord:
    if module not in snapshot.file_counts:
        raise ContractViolation(f"window {snapshot.window} has no file count for module {module}")
    boundary, prs = tallies.boundary, tallies.prs
    pr_window = snapshot.window - tallies.pr_offset
    current = boundary[(snapshot.window, module)]
    relative = absolute = per_30_days = previous_boundary = None
    if previous is not None:
        previous_boundary = boundary[(previous.window, module)]
        relative, absolute, per_30_days = _Growth(previous, previous_boundary, current).values(
            snapshot.ended_at
        )
    return ModuleWindowRecord(
        repo_id=repo,
        module=module,
        window=snapshot.window,
        file_count=snapshot.file_counts[module],
        previous_window=None if previous is None else previous.window,
        boundary=current,
        previous_boundary=previous_boundary,
        relative_growth=relative,
        absolute_growth=absolute,
        growth_per_30_days=per_30_days,
        prs_touching=prs.touching(pr_window, module),
        prs_in_window=prs.in_window(pr_window),
        prs_ok_in_window=prs.ok_in_window(pr_window),
    )


@dataclass(frozen=True, slots=True)
class _Tallies:
    """As contagens já feitas: fronteira por (janela, módulo) e PRs por janela."""

    boundary: Counter[tuple[int, str]]
    prs: "_PullRequestCounts"
    pr_offset: int = 0


class _PullRequestCounts:
    """PRs do censo do repositório por janela fixa, e os que tocaram cada módulo (só ``ok``)."""

    def __init__(
        self,
        repo: RepoId,
        pull_requests: Iterable[PullRequestRecord],
        pr_edges: Iterable[PullRequestEdgeRecord],
    ) -> None:
        window_of = {
            pr.pr_id: pr.fixed_window
            for pr in pull_requests
            if pr.repo_id == repo and pr.fixed_window is not None
        }
        self._total: Counter[int] = Counter(window_of.values())
        self._ok: Counter[int] = Counter()
        self._touching: Counter[tuple[int, str]] = Counter()
        for row in pr_edges:
            window = window_of.get(row.pr_id)
            if row.repo_id != repo or window is None or row.status is not PrEdgeStatus.OK:
                continue
            self._ok[window] += 1
            for module in set(row.touched_modules):
                self._touching[(window, module)] += 1

    def in_window(self, window: int) -> int:
        return self._total[window]

    def ok_in_window(self, window: int) -> int:
        return self._ok[window]

    def touching(self, window: int, module: str) -> int:
        return self._touching[(window, module)]
