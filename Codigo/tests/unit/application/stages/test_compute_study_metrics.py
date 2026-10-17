from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from revarq.adapters.analysis.statsmodels_residuals import StatsmodelsResiduals
from revarq.application.funnel_v13.evidence import PairInputs, StructuralMeasures
from revarq.application.stages.compute_study_metrics import (
    ComputeStudyMetrics,
    StudyMetricsInputs,
    StudyMetricsOutputs,
    StudyMetricsRules,
)
from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.review_state import ReviewState
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.study.calendar import STUDY_CALENDAR
from revarq.domain.study.sar_weights import DEFAULT_SAR_WEIGHTS, SarWeights
from tests.fakes.contract_builders import pull_request_record, repo, repository
from tests.fakes.detail_builders import file_row, inline_row, review_row
from tests.fakes.in_memory_records import InMemoryRecords

_DAY = datetime(2023, 8, 1, tzinfo=UTC)  # janela 1: [2023-07-01, 2023-09-29)


class _Messages:
    def __init__(self) -> None:
        self.infos: list[str] = []

    def info(self, message: str) -> None:
        self.infos.append(message)

    def failure(self, unit: str, reason: str) -> None:
        raise AssertionError(unit)


def _pr(pr_id: int, at: datetime = _DAY, name: str = "o/r", **changes: Any) -> Any:
    fields: dict[str, Any] = {
        "created_at": at,
        "merged_at": at + timedelta(days=2),
        "touched_modules": (),
        "touched_module_count": 0,
    }
    return pull_request_record(pr_id, name, **{**fields, **changes})


def _decision(name: str, *, structural: bool = True, rq4: bool = True) -> FunnelDecisionRecord:
    def pick(on: bool) -> Decision:
        return Decision.ELEGIVEL if on else Decision.NAO_ELEGIVEL

    return FunnelDecisionRecord(
        repo_id=repo(name),
        language=Language.PYTHON,
        position=1,
        rq1=Decision.ELEGIVEL,
        rq2=pick(structural),
        rq3=pick(structural),
        rq4=pick(rq4),
        failed_criterion=None,
    )


class _Tables:
    def __init__(self) -> None:
        self.repositories: InMemoryRecords[Any] = InMemoryRecords()
        self.pull_requests: InMemoryRecords[Any] = InMemoryRecords()
        self.windows: InMemoryRecords[Any] = InMemoryRecords()
        self.reliability: InMemoryRecords[Any] = InMemoryRecords()


def _stage(  # noqa: PLR0913 - cada tabela de entrada é opcional
    prs: list[Any],
    *,
    decisions: list[FunnelDecisionRecord] | None = None,
    reviews: list[Any] | None = None,
    inline: list[Any] | None = None,
    names: tuple[str, ...] = ("o/r",),
    n_min: int = 2,
    weights: SarWeights = DEFAULT_SAR_WEIGHTS,
    structures: dict[Any, StructuralMeasures] | None = None,
    metadata: dict[Any, RepositoryMetadata] | None = None,
    layouts: Any = None,
    paths: dict[int, tuple[str, ...]] | None = None,
) -> tuple[ComputeStudyMetrics, _Tables]:
    tables = _Tables()
    files = [
        file_row(p.pr_id, path, p.repo_id.full_name)
        for p in prs
        for path in (paths or {}).get(p.pr_id, ("src/m1.py", "src/m2.py"))
    ]
    inputs = StudyMetricsInputs(
        repositories=InMemoryRecords(
            [repository(name, status=RepositoryStatus.STARTER) for name in names]
        ),
        pull_requests=InMemoryRecords(prs),
        files=InMemoryRecords(files),
        reviews=InMemoryRecords(reviews or []),
        inline_comments=InMemoryRecords(inline or []),
        conversation_comments=InMemoryRecords(),
        commits=InMemoryRecords(),
        decisions=lambda: [_decision(n) for n in names] if decisions is None else decisions,
        structures=lambda: structures or {},
        metadata=lambda: metadata or {},
        layouts=layouts,
    )
    outputs = StudyMetricsOutputs(
        tables.repositories, tables.pull_requests, tables.windows, tables.reliability
    )
    rules = StudyMetricsRules(STUDY_CALENDAR, weights, n_min, BotDetector(), AiAgentDetector())
    stage = ComputeStudyMetrics(inputs, outputs, rules, StatsmodelsResiduals(), _Messages())
    return stage, tables


def _review(pr_id: int, review_id: str, login: str, hours: float, at: datetime = _DAY) -> Any:
    return review_row(
        pr_id,
        review_id,
        author_login=login,
        state=ReviewState.APPROVED,
        body="",
        submitted_at=at + timedelta(hours=hours),
    )


def test_repository_metrics_are_computed_over_human_prs_only() -> None:
    prs = [
        _pr(1),
        _pr(2, _DAY + timedelta(days=1)),
        _pr(3, _DAY + timedelta(days=2)),
        _pr(4, _DAY + timedelta(days=3), author_login="dependabot[bot]", author_is_bot=True),
    ]
    reviews = [
        _review(1, "a", "bob", 10),
        _review(2, "b", "bob", 5, _DAY + timedelta(days=1)),
        _review(2, "c", "carol", 6, _DAY + timedelta(days=1)),
        _review(4, "d", "bob", 1, _DAY + timedelta(days=3)),  # PR de bot: fora
    ]
    stage, tables = _stage(prs, reviews=reviews)

    stage.run()

    (row,) = tables.repositories.read_all()
    assert (row.human_prs, row.reviewed_prs) == (3, 2)
    assert row.dr == pytest.approx(2 / 3)
    assert row.ti_hours == pytest.approx(7.5)  # mediana de 10 h e 5 h
    assert row.ar == pytest.approx(3 / 2)  # 3 reviews válidos em 2 PRs revisados
    assert row.nr == 2


def test_the_weighted_sar_follows_the_activity_and_stays_in_zero_one() -> None:
    prs = [_pr(1), _pr(2, _DAY + timedelta(days=1)), _pr(3, _DAY + timedelta(days=2))]
    reviews = [
        _review(2, "a", "bob", 5, _DAY + timedelta(days=1)),
        _review(3, "b", "bob", 5, _DAY + timedelta(days=2)),
        _review(3, "c", "carol", 6, _DAY + timedelta(days=2)),
    ]
    inline = [
        inline_row(
            3,
            "i1",
            prs[0].repo_id.full_name,
            review_id="b",
            path="src/m1.py",
            created_at=_DAY + timedelta(days=2, hours=5),
        ),
        inline_row(
            3,
            "i2",
            prs[0].repo_id.full_name,
            review_id="c",
            path="src/m2.py",
            created_at=_DAY + timedelta(days=2, hours=6),
        ),
    ]
    stage, tables = _stage(prs, reviews=reviews, inline=inline)

    stage.run()

    sar = {row.pr_id: row.sar for row in tables.pull_requests.read_all()}
    assert sar[1] < sar[2] < sar[3]
    assert all(0.0 <= value <= 1.0 for value in sar.values())
    row3 = next(r for r in tables.pull_requests.read_all() if r.pr_id == 3)
    assert (row3.coverage, row3.reviewers, row3.valid_reviews) == (1.0, 2, 2)
    # o resíduo é do SAR sobre o tamanho e o efeito fixo de repositório
    assert all(r.sar_residual is not None for r in tables.pull_requests.read_all())


def test_only_repositories_eligible_to_rq2_rq3_or_rq4_enter_the_sar_population() -> None:
    prs = [_pr(1, name="o/r"), _pr(2, name="o/r"), _pr(1, name="x/y"), _pr(2, name="x/y")]
    decisions = [_decision("o/r"), _decision("x/y", structural=False, rq4=False)]
    stage, tables = _stage(prs, decisions=decisions, names=("o/r", "x/y"))

    stage.run()

    assert {r.repo_id.full_name for r in tables.pull_requests.read_all()} == {"o/r"}
    assert {r.repo_id.full_name for r in tables.repositories.read_all()} == {"o/r", "x/y"}


def test_the_weights_change_the_sar_but_not_the_equal_weight_sensitivity() -> None:
    prs = [_pr(1), _pr(2, _DAY + timedelta(days=1)), _pr(3, _DAY + timedelta(days=2))]
    reviews = [_review(3, "b", "bob", 5, _DAY + timedelta(days=2))]
    other = SarWeights(
        comments=0.1,
        iterations=0.1,
        coverage=0.1,
        reviewers=0.7,
        justifications=DEFAULT_SAR_WEIGHTS.justifications,
    )
    default_stage, default_tables = _stage(prs, reviews=reviews)
    other_stage, other_tables = _stage(prs, reviews=reviews, weights=other)

    default_stage.run()
    other_stage.run()

    by_default = {r.pr_id: r for r in default_tables.pull_requests.read_all()}
    by_other = {r.pr_id: r for r in other_tables.pull_requests.read_all()}
    assert by_default[3].sar != by_other[3].sar
    assert by_default[3].sar_equal == by_other[3].sar_equal


def test_exposure_x_k_needs_n_min_reviewed_prs_in_the_window() -> None:
    first, second = _DAY, _DAY + timedelta(days=100)  # janelas 1 e 2
    prs = [_pr(1, first), _pr(2, first), _pr(3, second), _pr(4, second)]
    reviews = [
        _review(1, "a", "bob", 1, first),
        _review(2, "b", "bob", 1, first),
        _review(3, "c", "bob", 1, second),  # só um revisado na janela 2
    ]
    stage, tables = _stage(prs, reviews=reviews, n_min=2)

    stage.run()

    rows = {r.window: r for r in tables.windows.read_all()}
    assert len(rows) == 13
    assert (rows[1].prs, rows[1].reviewed_prs) == (2, 2)
    assert rows[1].exposure is not None
    assert (rows[2].prs, rows[2].reviewed_prs, rows[2].exposure) == (2, 1, None)
    assert rows[3].exposure is None
    assert all(r.eligible_rq4 for r in rows.values())


def test_the_reliability_row_exists_even_when_it_cannot_be_estimated() -> None:
    stage, tables = _stage([_pr(1), _pr(2)])

    stage.run()

    (row,) = tables.reliability.read_all()
    assert row.scope == "rq4"
    assert (row.reliability, row.verdict) == (None, None)


def test_a_pr_merged_after_the_cutoff_or_before_the_period_is_not_measured() -> None:
    late = datetime(2026, 10, 24, tzinfo=UTC)
    early = datetime(2023, 6, 20, tzinfo=UTC)
    prs = [_pr(1), _pr(2), _pr(3, late - timedelta(days=1)), _pr(4, early)]
    stage, tables = _stage(prs)

    stage.run()

    (row,) = tables.repositories.read_all()
    assert row.human_prs == 2  # o PR 3 (2026-10-25) e o PR 4 (2023-06-22) ficam fora do período
    assert {r.pr_id for r in tables.pull_requests.read_all()} == {1, 2}


def test_without_pull_requests_or_decisions_the_stage_refuses() -> None:
    stage, _ = _stage([])
    with pytest.raises(ContractViolation, match="consolidate"):
        stage.run()
    stage, _ = _stage([_pr(1)], decisions=[])
    with pytest.raises(ContractViolation, match="select-repos"):
        stage.run()


def test_two_runs_write_the_same_rows() -> None:
    prs = [_pr(1), _pr(2, _DAY + timedelta(days=1))]
    reviews = [_review(2, "a", "bob", 5, _DAY + timedelta(days=1))]
    first, first_tables = _stage(prs, reviews=reviews)
    second, second_tables = _stage(list(reversed(prs)), reviews=reviews)

    first.run()
    second.run()

    assert first_tables.pull_requests.read_all() == second_tables.pull_requests.read_all()
    assert first_tables.windows.read_all() == second_tables.windows.read_all()
    assert (
        replace(first_tables.repositories.read_all()[0]) == second_tables.repositories.read_all()[0]
    )


def test_growth_comes_from_the_recorded_snapshots_of_the_repository() -> None:
    first, second = _DAY, _DAY + timedelta(days=100)  # janelas 1 e 2
    prs = [_pr(1, first), _pr(2, first), _pr(3, second), _pr(4, second)]
    reviews = [_review(p, f"r{p}", "bob", 1, first if p < 3 else second) for p in (1, 2, 3, 4)]
    edges = (3, 10, 15, 15, 12, *([None] * 9))  # E_0 a E_13
    pairs = PairInputs((2, 2, *([0] * 11)), edges)
    structure = StructuralMeasures(5, 5, 25, 100, 100, 50, 0, 2, pairs=pairs)
    stage, tables = _stage(
        prs, reviews=reviews, structures={repo("o/r"): structure}, decisions=None
    )

    stage.run()

    rows = {r.window: r for r in tables.windows.read_all()}
    assert (rows[1].edges, rows[2].edges, rows[3].edges) == (10, 15, 15)
    assert rows[1].growth == pytest.approx((15 - 10) / 10)
    assert rows[2].growth == pytest.approx(0.0)
    assert rows[3].growth == pytest.approx((12 - 15) / 15)
    assert rows[4].growth is None  # falta E_5
    assert rows[13].growth is None  # a janela 13 não tem desfecho no modelo principal
    assert rows[1].valid_pair
    assert rows[2].valid_pair
    assert not rows[3].valid_pair  # x_3 vazio: nenhum PR revisado na janela 3


def test_a_repository_without_the_14_snapshots_has_exposure_but_no_growth() -> None:
    stage, tables = _stage([_pr(1), _pr(2)], reviews=[_review(1, "a", "bob", 1)])

    stage.run()

    assert all(r.edges is None and r.growth is None for r in tables.windows.read_all())


def test_the_repository_characteristics_come_from_the_recorded_evidence() -> None:
    info = RepositoryMetadata(
        repo("o/r"),
        "Python",
        100,
        50,
        datetime(2026, 10, 1, tzinfo=UTC),
        "main",
        created_at=datetime(2016, 10, 24, tzinfo=UTC),
        has_ci=True,
    )
    structure = StructuralMeasures(5, 5, 25, 100, 100, 50, 0, 2, production_loc=12_345)
    prs = [_pr(1), _pr(2, author_login="carol"), _pr(3, author_login="bob", author_is_bot=True)]
    stage, tables = _stage(prs, structures={repo("o/r"): structure}, metadata={repo("o/r"): info})

    stage.run()

    (row,) = tables.repositories.read_all()
    assert row.production_loc == 12_345
    assert row.has_ci is True
    assert row.age_years == pytest.approx(10.0, abs=0.01)  # 2016-10-24 a 2026-10-24
    assert row.contributors == 2  # alice e carol; o bot não conta


def test_without_the_evidence_the_characteristics_are_na() -> None:
    stage, tables = _stage([_pr(1), _pr(2)])

    stage.run()

    (row,) = tables.repositories.read_all()
    assert (row.production_loc, row.age_years, row.has_ci) == (None, None, None)
    assert row.contributors == 1


class _Layouts:
    def layout_of(self, repo_id: Any, language: Language) -> FrozenLayout:
        return FrozenLayout(
            Language.PYTHON,
            ("src",),
            (
                FrozenModule("a", "src/a", ModuleRule.PYTHON_SUBPACKAGE),
                FrozenModule("b", "src/b", ModuleRule.PYTHON_SUBPACKAGE),
            ),
        )


def test_the_module_count_control_comes_from_the_frozen_layout_not_from_the_archive() -> None:
    prs = [_pr(1), _pr(2, _DAY + timedelta(days=1)), _pr(3, _DAY + timedelta(days=2))]
    paths = {
        1: ("src/a/x.py",),
        2: ("src/a/x.py", "src/a/y.py"),  # dois arquivos, um módulo
        3: ("src/a/x.py", "src/b/z.py"),  # dois módulos
    }
    stage, tables = _stage(prs, layouts=_Layouts(), paths=paths)

    stage.run()

    counts = {r.pr_id: r.touched_module_count for r in tables.pull_requests.read_all()}
    assert counts == {1: 1, 2: 1, 3: 2}  # o arquivo grava 0 em todos; o resíduo usa estes


def test_without_a_layout_the_stored_count_is_used_and_the_missing_control_is_logged() -> None:
    stage, tables = _stage([_pr(1), _pr(2, _DAY + timedelta(days=1))])
    messages: Any = stage._logger

    stage.run()

    assert {r.touched_module_count for r in tables.pull_requests.read_all()} == {0}
    assert any("no pull request has a module count" in m for m in messages.infos)
