from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from revarq.adapters.analysis.statsmodels_residuals import StatsmodelsResiduals
from revarq.application.stages.compute_study_metrics import (
    ComputeStudyMetrics,
    StudyMetricsInputs,
    StudyMetricsOutputs,
    StudyMetricsRules,
)
from revarq.application.study_module_pairs import PrObservation, module_pair_records
from revarq.application.study_structure import SnapshotTables, StudyStructureInputs
from revarq.domain.errors import PermanentError
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_coverage_record import SnapshotCoverageRecord
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind, SnapshotEdgeRecord
from revarq.domain.models.snapshot_module_record import SnapshotModuleRecord
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.study.calendar import STUDY_CALENDAR as CAL
from revarq.domain.study.module_pairs import ModulePair
from revarq.domain.study.sar_weights import DEFAULT_SAR_WEIGHTS
from tests.fakes.contract_builders import pull_request_record, repo, repository
from tests.fakes.detail_builders import file_row, review_row
from tests.fakes.in_memory_records import InMemoryRecords

_NAME = "o/r"
_DAY = datetime(2023, 8, 1, tzinfo=UTC)  # janela 1: entre S_0 e S_1
_LAYOUT = FrozenLayout(
    Language.PYTHON,
    ("src",),
    (
        FrozenModule("a", "src/a", ModuleRule.PYTHON_SUBPACKAGE),
        FrozenModule("b", "src/b", ModuleRule.PYTHON_SUBPACKAGE),
    ),
)


class _Layouts:
    def layout_of(self, repo_id: Any, language: Language) -> FrozenLayout:
        return _LAYOUT


class _Messages:
    def __init__(self) -> None:
        self.infos: list[str] = []

    def info(self, message: str) -> None:
        self.infos.append(message)

    def failure(self, unit: str, reason: str) -> None:
        raise AssertionError(unit)


def _edge(window: int, source: str, target: str) -> SnapshotEdgeRecord:
    a, b = source.split("/")[1], target.split("/")[1]
    kind = SnapshotEdgeKind.INTRA if a == b else SnapshotEdgeKind.BETWEEN
    return SnapshotEdgeRecord(repo(_NAME), window, source, target, a, b, kind, "fake")


def _snapshots(
    *, edges_after_s0: bool = True, unparsed: dict[int, int] | None = None
) -> StudyStructureInputs:
    unparsed = unparsed or {}
    snapshots, edges, modules, coverage = [], [], [], []
    for window in range(1, CAL.count + 3):
        moment = CAL.snapshot_moment(window - 1) - timedelta(seconds=1)
        snapshots.append(
            SnapshotRecord(repo(_NAME), window, moment, Sha(f"{window:040x}"), moment, None)
        )
        edges.append(_edge(window, "src/a/x.py", "src/b/y.py"))
        if window >= 2 and edges_after_s0:  # S_1 em diante tem uma aresta a mais saindo de a
            edges.append(_edge(window, "src/a/x2.py", "src/b/y.py"))
        modules += [
            SnapshotModuleRecord(repo(_NAME), window, "a", 2),
            SnapshotModuleRecord(repo(_NAME), window, "b", 1),
        ]
        coverage.append(SnapshotCoverageRecord(repo(_NAME), window, 3, unparsed.get(window, 0)))
    return StudyStructureInputs(
        InMemoryRecords(snapshots),
        InMemoryRecords(edges),
        InMemoryRecords(modules),
        InMemoryRecords(coverage),
    )


def _run(structure: StudyStructureInputs, layouts: Any = None) -> tuple[Any, _Messages]:
    prs = [
        pull_request_record(
            i,
            _NAME,
            created_at=_DAY + timedelta(hours=i),
            merged_at=_DAY + timedelta(hours=i + 30),
            touched_modules=(),
            touched_module_count=0,
        )
        for i in (1, 2, 3)
    ]
    files = [file_row(i, "src/a/x.py", _NAME) for i in (1, 2, 3)]
    reviews = [
        review_row(i, f"r{i}", submitted_at=_DAY + timedelta(hours=i + 1)) for i in (1, 2, 3)
    ]
    elegivel = Decision.ELEGIVEL
    decision = FunnelDecisionRecord(
        repo_id=repo(_NAME),
        language=Language.PYTHON,
        position=1,
        rq1=elegivel,
        rq2=elegivel,
        rq3=elegivel,
        rq4=elegivel,
        failed_criterion=None,
    )
    pairs: InMemoryRecords[Any] = InMemoryRecords()
    windows: InMemoryRecords[Any] = InMemoryRecords()
    totals: InMemoryRecords[Any] = InMemoryRecords()
    messages = _Messages()
    ComputeStudyMetrics(
        StudyMetricsInputs(
            repositories=InMemoryRecords([repository(_NAME)]),
            pull_requests=InMemoryRecords(prs),
            files=InMemoryRecords(files),
            reviews=InMemoryRecords(reviews),
            inline_comments=InMemoryRecords(),
            conversation_comments=InMemoryRecords(),
            commits=InMemoryRecords(),
            decisions=lambda: [decision],
            structures=dict,
            snapshots=structure,
            layouts=layouts or _Layouts(),
        ),
        StudyMetricsOutputs(
            InMemoryRecords(),
            InMemoryRecords(),
            windows,
            InMemoryRecords(),
            pairs,
            totals,
        ),
        StudyMetricsRules(CAL, DEFAULT_SAR_WEIGHTS, 2, BotDetector(), AiAgentDetector()),
        StatsmodelsResiduals(),
        messages,
    ).run()
    _run.totals = totals.read_all()  # type: ignore[attr-defined]
    return (pairs.read_all(), windows.read_all()), messages


def _pair(rows: list[Any], module: str, pair: int) -> Any:
    return next(r for r in rows if r.module == module and r.pair == pair)


def test_churn_delta_i_and_sar_of_a_module_in_its_pair() -> None:
    (pairs, _), _ = _run(_snapshots())

    first = _pair(pairs, "a", 1)  # S_0 -> S_1, janela 1
    assert (first.files_before, first.churn_between, first.churn_total) == (2, 1, 1)
    assert (first.instability_before, first.instability_after) == (1.0, 1.0)
    assert first.delta_i == 0.0
    assert first.prs == 3
    assert first.sar_mean is not None
    assert first.sar_shrunk == pytest.approx(first.sar_mean)
    assert first.sar_residual is not None

    quiet = _pair(pairs, "a", 2)  # S_1 -> S_2: nada mudou e ninguém revisou
    assert (quiet.churn_between, quiet.prs, quiet.sar_mean) == (0, 0, None)
    other = _pair(pairs, "b", 1)  # b só recebe aresta: nenhuma sai dele
    assert other.churn_between == 0
    assert other.instability_before == 0.0


def test_every_module_gets_fourteen_pairs_the_last_being_the_41_day_remainder() -> None:
    (pairs, _), _ = _run(_snapshots())

    assert sorted({r.pair for r in pairs}) == list(range(1, 15))
    assert len([r for r in pairs if r.module == "a"]) == 14


def test_a_snapshot_with_low_parse_coverage_makes_both_its_pairs_na() -> None:
    (pairs, _), _ = _run(_snapshots(unparsed={2: 2}))  # S_1: 1 de 3 lido

    for pair in (1, 2):
        row = _pair(pairs, "a", pair)
        assert (row.churn_between, row.na_reason) == (None, "snapshot_indisponivel")
    assert _pair(pairs, "a", 3).churn_between == 0


def test_the_repository_window_edges_and_growth_come_from_the_stored_snapshots() -> None:
    (_, windows), _ = _run(_snapshots())

    first = next(w for w in windows if w.window == 1)
    assert (first.edges, first.growth) == (2, 0.0)  # E_1 = E_2 = 2


def test_a_missing_layout_leaves_the_churn_but_not_the_sar() -> None:
    class _NoLayout:
        def layout_of(self, repo_id: Any, language: Language) -> FrozenLayout:
            raise PermanentError("no layout")

    (pairs, _), messages = _run(_snapshots(), _NoLayout())

    first = _pair(pairs, "a", 1)
    assert (first.churn_between, first.prs, first.sar_mean) == (1, 0, None)
    assert any("no module SAR" in m for m in messages.infos)


def test_module_totals_carry_the_whole_period_sar_and_the_final_structure() -> None:
    _run(_snapshots())
    totals = {r.module: r for r in _run.totals}  # type: ignore[attr-defined]

    a = totals["a"]
    assert (a.prs, a.files) == (3, 2)
    assert a.sar_mean is not None
    assert a.sar_shrunk == pytest.approx(a.sar_mean)
    assert (a.instability, a.boundary) == (1.0, 2)  # duas arestas a -> b no S_14
    b = totals["b"]
    assert (b.prs, b.sar_mean, b.instability, b.boundary) == (0, None, 0.0, 2)


def test_module_totals_are_na_when_the_final_snapshot_is_unusable() -> None:
    _run(_snapshots(unparsed={15: 2}))
    totals = {r.module: r for r in _run.totals}  # type: ignore[attr-defined]

    assert (totals["a"].instability, totals["a"].boundary, totals["a"].files) == (None, None, None)


def test_the_parse_coverage_cut_of_a_snapshot_is_the_configured_one() -> None:
    structure = _snapshots(unparsed={3: 1})  # 2 de 3 arquivos lidos: 67%
    strict, lenient = (SnapshotTables(structure, _Messages(), ratio) for ratio in (0.9, 0.5))
    strict.load()
    lenient.load()

    assert not strict.of(repo(_NAME)).views[2].usable  # type: ignore[union-attr]
    assert lenient.of(repo(_NAME)).views[2].usable  # type: ignore[union-attr]


class _Tables:
    modules = ("a", "b")

    def of(self, repo_id: Any) -> Any:
        return self

    def pair(self, *args: Any) -> ModulePair:
        return ModulePair("a", 1, 0, 0, None, None, None)


def _observations(name: str, sar_a: list[float], sar_b: list[float]) -> list[PrObservation]:
    found = []
    for module, values in (("a", sar_a), ("b", sar_b)):
        for i, value in enumerate(values):
            found.append(
                PrObservation(
                    repo(name), _DAY + timedelta(hours=i), [f"src/{module}/x.py"], value, None
                )
            )
    return found


def _shrunk_a(rows: list[Any], name: str) -> float:
    row = next(r for r in rows if r.repo_id == repo(name) and r.module == "a" and r.pair == 1)
    assert row.sar_shrunk is not None
    return float(row.sar_shrunk)


def test_the_shrinkage_variances_are_estimated_over_all_repositories_not_one_by_one() -> None:
    mine = _observations("o/r1", [0.30, 0.31, 0.32], [0.60, 0.61, 0.62])  # unidades bem separadas
    noisy = _observations("o/r2", [0.1, 0.9, 0.5], [0.9, 0.1, 0.5])  # muito ruído dentro
    languages = {repo("o/r1"): Language.PYTHON, repo("o/r2"): Language.PYTHON}

    def shrunk(observations: list[PrObservation]) -> float:
        rows = module_pair_records(
            observations,
            _Tables(),  # type: ignore[arg-type]
            _Layouts(),
            languages,
            languages,
            CAL,
            _Messages(),
        )
        return _shrunk_a(rows, "o/r1")

    # com o ruído do outro repositório no mesmo cálculo, τ² cai e a unidade é mais encolhida
    assert shrunk([*mine, *noisy]) != pytest.approx(shrunk(mine), abs=1e-3)
