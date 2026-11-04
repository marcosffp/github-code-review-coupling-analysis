"""Relatório de monitoramento (seção 8.4): progresso, custo por etapa e projeção de término."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from revarq.domain.funnel.events import STAGES, FunnelEventRecord
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["LanguageProgress", "MonitoringReport", "StageSummary", "build_report"]

_RATE_WINDOW: Final = timedelta(hours=6)
_SECONDS_PER_HOUR: Final = 3600.0


@dataclass(frozen=True, slots=True)
class StageSummary:
    """``etapa_resumo`` de uma etapa: entrada, resultados, custo e custo por aprovado."""

    stage: str
    entered: int
    passed: int
    rejected: int
    indeterminate: int
    failed: int
    seconds: float
    cpu_seconds: float
    requests: int
    rate_limit_wait_seconds: float
    seconds_per_approved: float | None


@dataclass(frozen=True, slots=True)
class LanguageProgress:
    processed: int
    approved: int


@dataclass(frozen=True, slots=True)
class MonitoringReport:
    discovered: int
    processed: int
    approved: int
    pending: int
    target: int
    languages: Mapping[Language, LanguageProgress]
    stages: tuple[StageSummary, ...]
    wasted_seconds: float
    approved_per_hour: float | None
    harvests_per_hour: float | None
    projected_hours: float | None
    hours_left: float | None

    @property
    def on_track(self) -> bool | None:
        """``None`` sem prazo informado ou sem taxa medida ainda."""
        if self.hours_left is None or self.projected_hours is None:
            return None
        return self.projected_hours <= self.hours_left

    def render(self) -> str:
        lines = [
            f"funnel: {self.processed}/{self.discovered} processed, "
            f"{self.approved}/{self.target} approved, {self.pending} pending",
            "language: "
            + ", ".join(
                f"{language.value} {item.approved}/{item.processed} approved"
                for language, item in self.languages.items()
            ),
        ]
        lines += [_stage_line(stage) for stage in self.stages if stage.entered]
        lines.append(f"wasted: {self.wasted_seconds:.0f}s spent on candidates not approved")
        lines.append(self._projection_line())
        return "\n".join(lines)

    def _projection_line(self) -> str:
        if self.approved_per_hour is None:
            return "rate: not measured yet"
        harvests = "n/a" if self.harvests_per_hour is None else f"{self.harvests_per_hour:.1f}"
        text = f"rate: {self.approved_per_hour:.2f} approved/h, {harvests} complete harvests/h"
        if self.projected_hours is not None:
            text += f"; {self.projected_hours:.1f} h to the target"
        if self.hours_left is not None and self.on_track is not None:
            text += (
                f" vs {self.hours_left:.1f} h left ({'on track' if self.on_track else 'BEHIND'})"
            )
        return text


def _stage_line(stage: StageSummary) -> str:
    per = "n/a" if stage.seconds_per_approved is None else f"{stage.seconds_per_approved:.1f}s"
    return (
        f"{stage.stage}: in {stage.entered}, pass {stage.passed}, reject {stage.rejected}, "
        f"indet {stage.indeterminate}, fail {stage.failed}; {stage.seconds:.0f}s "
        f"({stage.cpu_seconds:.0f}s cpu, {stage.rate_limit_wait_seconds:.0f}s waiting), "
        f"{stage.requests} requests, {per} per approved"
    )


def build_report(  # noqa: PLR0913, PLR0917 - cada insumo é uma entrada distinta
    events: Sequence[FunnelEventRecord],
    decisions: Sequence[FunnelDecisionRecord],
    discovered: int,
    target: int,
    now: datetime,
    hours_left: float | None = None,
) -> MonitoringReport:
    approved_ids = {d.repo_id for d in decisions if d.approved}
    approved = len(approved_ids)
    rate = _approved_per_hour(events, approved_ids, now)
    remaining = max(target - approved, 0)
    return MonitoringReport(
        discovered=discovered,
        processed=len(decisions),
        approved=approved,
        pending=max(discovered - len(decisions), 0),
        target=target,
        languages=_languages(decisions),
        stages=tuple(_summary(stage, events, approved) for stage in STAGES),
        wasted_seconds=sum(e.seconds for e in events if e.repo_id not in approved_ids),
        approved_per_hour=rate,
        harvests_per_hour=_harvests_per_hour(events, now),
        projected_hours=None if not rate else remaining / rate,
        hours_left=hours_left,
    )


def _languages(decisions: Sequence[FunnelDecisionRecord]) -> dict[Language, LanguageProgress]:
    return {
        language: LanguageProgress(
            sum(d.language is language for d in decisions),
            sum(d.language is language and d.approved for d in decisions),
        )
        for language in Language
    }


def _summary(stage: str, events: Sequence[FunnelEventRecord], approved: int) -> StageSummary:
    latest = _latest_attempt(e for e in events if e.stage == stage)
    counts: dict[str, int] = defaultdict(int)
    for event in latest:
        counts[event.result] += 1
    spent = [e for e in events if e.stage == stage]
    seconds = sum(e.seconds for e in spent)
    return StageSummary(
        stage=stage,
        entered=len(latest),
        passed=counts["PASSA"],
        rejected=counts["REPROVA"],
        indeterminate=counts["INDET"],
        failed=counts["FALHA"] + counts["FP"],
        seconds=seconds,
        cpu_seconds=sum(e.cpu_seconds for e in spent),
        requests=sum(e.requests for e in spent),
        rate_limit_wait_seconds=sum(e.rate_limit_wait_seconds for e in spent),
        seconds_per_approved=None if approved == 0 else seconds / approved,
    )


def _latest_attempt(events: Iterable[FunnelEventRecord]) -> list[FunnelEventRecord]:
    """Um evento por candidato e etapa: a última tentativa é a que vale para os resultados."""
    best: dict[tuple[object, str], FunnelEventRecord] = {}
    for event in events:
        key = (event.repo_id, event.stage)
        if key not in best or event.attempt > best[key].attempt:
            best[key] = event
    return list(best.values())


def _approved_per_hour(
    events: Sequence[FunnelEventRecord], approved_ids: set[RepoId], now: datetime
) -> float | None:
    """Aprovados por hora na janela das últimas 6 h (ou desde o primeiro evento, se mais curto)."""
    if not events or not approved_ids:
        return None
    first = min(e.started_at for e in events)
    window = min(_RATE_WINDOW, now - first)
    if window.total_seconds() <= 0:
        return None
    last_event: dict[RepoId, datetime] = {}
    for event in events:
        if event.repo_id in approved_ids:
            last_event[event.repo_id] = max(
                last_event.get(event.repo_id, event.finished_at), event.finished_at
            )
    recent = sum(moment >= now - window for moment in last_event.values())
    return recent / (window.total_seconds() / _SECONDS_PER_HOUR)


def _harvests_per_hour(events: Sequence[FunnelEventRecord], now: datetime) -> float | None:
    """Coletas completas de PRs por hora (a produtividade que decide o prazo, seção 4.4)."""
    harvests = [e for e in events if e.stage == "harvest" and e.result in ("PASSA", "REPROVA")]
    if not harvests:
        return None
    first = min(e.started_at for e in harvests)
    window = min(_RATE_WINDOW, now - first)
    if window.total_seconds() <= 0:
        return None
    recent = sum(e.finished_at >= now - window for e in harvests)
    return recent / (window.total_seconds() / _SECONDS_PER_HOUR)
