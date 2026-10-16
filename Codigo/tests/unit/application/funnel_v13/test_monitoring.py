from datetime import UTC, datetime, timedelta

from revarq.application.funnel_v13.monitoring import build_report
from revarq.domain.funnel.events import FunnelEventRecord
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

_T0 = datetime(2026, 10, 24, tzinfo=UTC)


def _event(  # noqa: PLR0913, PLR0917 - um parâmetro por cenário
    name: str, stage: str, result: str, start: float, seconds: float = 10.0, attempt: int = 1
) -> FunnelEventRecord:
    return FunnelEventRecord(
        RepoId("a", name), Language.PYTHON, stage, 1, attempt, result, "why", None, None,
        "v1.3.0", _T0 + timedelta(seconds=start), _T0 + timedelta(seconds=start + seconds),
        1.0, 2, 0, 0, 0.5, "run",
    )  # fmt: skip


def _decision(
    name: str, rq1: Decision, language: Language = Language.PYTHON
) -> FunnelDecisionRecord:
    return FunnelDecisionRecord(
        RepoId("a", name),
        language,
        1,
        rq1,
        rq1,
        rq1,
        rq1,
        None if rq1 is Decision.ELEGIVEL else "T6",
    )


def _report(hours_left: float | None = None):  # type: ignore[no-untyped-def]
    events = [
        _event("ok", "universe", "PASSA", 0),
        _event("ok", "t6", "PASSA", 10),
        _event("ok", "harvest", "PASSA", 20, seconds=30),
        _event("no", "universe", "PASSA", 0),
        _event("no", "t6", "REPROVA", 10),
    ]
    decisions = [_decision("ok", Decision.ELEGIVEL), _decision("no", Decision.NAO_ELEGIVEL)]
    return build_report(events, decisions, 10, 4, _T0 + timedelta(hours=1), hours_left)


def test_progress_counts_and_languages() -> None:
    report = _report()

    assert (report.discovered, report.processed, report.approved, report.pending) == (10, 2, 1, 8)
    assert report.languages[Language.PYTHON].approved == 1
    assert report.languages[Language.TYPESCRIPT].processed == 0


def test_stage_summary_counts_results_cost_and_cost_per_approved() -> None:
    report = _report()
    stages = {s.stage: s for s in report.stages}

    assert (stages["t6"].entered, stages["t6"].passed, stages["t6"].rejected) == (2, 1, 1)
    assert stages["harvest"].entered == 1
    assert stages["t6"].requests == 4
    assert stages["t6"].seconds_per_approved == 20.0  # 20 s no total, 1 aprovado
    assert stages["structure"].entered == 0


def test_only_the_last_attempt_of_a_stage_counts_for_the_results() -> None:
    events = [
        _event("x", "t6", "FALHA", 0),
        _event("x", "t6", "PASSA", 20, attempt=2),
    ]
    report = build_report(
        events, [_decision("x", Decision.ELEGIVEL)], 1, 1, _T0 + timedelta(hours=1)
    )
    t6 = next(s for s in report.stages if s.stage == "t6")

    assert (t6.entered, t6.passed, t6.failed) == (1, 1, 0)
    assert t6.seconds == 20.0  # as duas tentativas custaram


def test_waste_is_the_time_spent_on_candidates_that_were_not_approved() -> None:
    assert _report().wasted_seconds == 20.0


def test_projection_compares_hours_to_the_target_with_the_hours_left() -> None:
    behind = _report(hours_left=1.0)
    on_track = _report(hours_left=100.0)

    assert behind.approved_per_hour is not None
    assert behind.projected_hours is not None
    assert behind.on_track is False
    assert on_track.on_track is True
    assert "BEHIND" in behind.render()
    assert "on track" in on_track.render()


def test_without_events_the_rate_is_not_measured() -> None:
    report = build_report([], [], 0, 5, _T0)

    assert report.approved_per_hour is None
    assert report.on_track is None
    assert "not measured" in report.render()
