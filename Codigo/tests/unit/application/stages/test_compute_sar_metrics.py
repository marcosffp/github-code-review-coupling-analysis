from dataclasses import replace
from typing import Any

import pytest

from revarq.application.sar_metrics_checks import check_module_window_rows, check_pull_request_rows
from revarq.application.stages.compute_metrics import (
    ComputeMetrics,
    MetricsInputs,
    MetricsOutputs,
    SarMetricsInputs,
    SarMetricsOutputs,
    SarMetricsSetup,
)
from revarq.domain.errors import ContractViolation
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.repository_status import RepositoryStatus
from tests.fakes.contract_builders import pull_request_record, releases, repository
from tests.fakes.detail_builders import review_row
from tests.fakes.in_memory_records import InMemoryRecords
from tests.fakes.module_window_builders import module_window_row
from tests.fakes.pr_edge_builders import pr_edge_row
from tests.fakes.sar_builders import module_window_sar_row, sar_row


class _Messages:
    def __init__(self) -> None:
        self.infos: list[str] = []

    def info(self, message: str) -> None:
        self.infos.append(message)

    def warning(self, message: str) -> None:
        self.infos.append(message)

    def failure(self, unit: str, reason: str) -> None:
        raise AssertionError(unit)


class _ZeroResiduals:
    def residuals(self, response: Any, numeric: Any, categorical: Any) -> list[float]:
        return [0.0 for _ in response]


def _prs() -> list[Any]:
    return [
        pull_request_record(
            1, fixed_window=2, reviewer_count=0, comment_count=0, discussed_files=0
        ),
        pull_request_record(2, fixed_window=2, reviewer_count=2, comment_count=4),
        pull_request_record(3, fixed_window=3, reviewer_count=1),
        pull_request_record(4),  # sem janela fixa: fora da população
        pull_request_record(1, "x/other", fixed_window=2, window=None),  # repositório não titular
    ]


class _Tables:
    def __init__(self) -> None:
        self.pull_requests: InMemoryRecords[PullRequestSarRecord] = InMemoryRecords()
        self.module_windows: InMemoryRecords[ModuleWindowSarRecord] = InMemoryRecords()


def _stage(
    *,
    windows: list[Any] | None = None,
    edges: list[Any] | None = None,
    prs: list[Any] | None = None,
) -> tuple[ComputeMetrics, _Tables, _Messages]:
    tables = _Tables()
    outputs = SarMetricsOutputs(tables.pull_requests, tables.module_windows)
    messages = _Messages()
    setup = SarMetricsSetup(
        SarMetricsInputs(
            repositories=InMemoryRecords(
                [repository("o/r"), repository("x/other", status=RepositoryStatus.RESERVE)]
            ),
            reviews=InMemoryRecords([review_row(2)]),
            inline_comments=InMemoryRecords(),
            conversation_comments=InMemoryRecords(),
            pr_edges=InMemoryRecords(
                [pr_edge_row(1, touched_modules=("a",)), pr_edge_row(2, touched_modules=("a",))]
                if edges is None
                else edges
            ),
            module_windows=InMemoryRecords(
                [module_window_row("a", 2), module_window_row("a", 3)]
                if windows is None
                else windows
            ),
        ),
        outputs,
        _ZeroResiduals(),
        messages,
    )
    stage = ComputeMetrics(
        MetricsInputs(
            InMemoryRecords(_prs() if prs is None else prs),
            InMemoryRecords(),
            InMemoryRecords(),
            InMemoryRecords(list(releases(2))),
        ),
        MetricsOutputs(InMemoryRecords(), InMemoryRecords()),
        setup,
    )
    return stage, tables, messages


def test_writes_both_new_tables_for_the_starters_of_the_main_population() -> None:
    stage, tables, messages = _stage()

    stage.run()

    rows = tables.pull_requests.read_all()
    assert [(r.repo_id.value, r.pr_id) for r in rows] == [("o__r", 1), ("o__r", 2), ("o__r", 3)]
    assert all(r.sar_residual == 0.0 for r in rows)
    assert rows[1].approval_count == 1
    windows = tables.module_windows.read_all()
    assert [(w.module, w.window, w.prs_count) for w in windows] == [("a", 2, 2), ("a", 3, 0)]
    assert messages.infos == []


def test_without_the_study_setup_only_the_legacy_tables_are_written() -> None:
    stage, _, _ = _stage()
    legacy_only = ComputeMetrics(stage._inputs, stage._outputs)

    legacy_only.run()

    assert len(stage._outputs.pull_request_metrics.read_all()) > 0  # type: ignore[attr-defined]


def test_no_fixed_window_skips_the_pr_table_and_the_module_table_with_a_warning() -> None:
    stage, tables, messages = _stage(prs=[pull_request_record(1)])

    stage.run()

    assert tables.pull_requests.read_all() == []
    assert tables.module_windows.read_all() == []
    assert len(messages.infos) == 1
    assert "metricas_pr_sar skipped" in messages.infos[0]


def test_missing_edges_or_windows_skip_only_the_module_table() -> None:
    cases: list[dict[str, Any]] = [{"windows": []}, {"edges": []}]
    for kwargs in cases:
        stage, tables, messages = _stage(**kwargs)

        stage.run()

        assert len(tables.pull_requests.read_all()) == 3
        assert tables.module_windows.read_all() == []
        assert "metricas_modulo_janela skipped" in messages.infos[0]


def test_the_row_checks_reject_repeated_keys_unknown_pull_requests_and_wrong_counts() -> None:
    prs = [pull_request_record(1, fixed_window=1), pull_request_record(2, fixed_window=1)]

    check_pull_request_rows([sar_row(1), sar_row(2)], prs)
    with pytest.raises(ContractViolation, match="repeated"):
        check_pull_request_rows([sar_row(1), sar_row(1)], prs)
    with pytest.raises(ContractViolation, match="missing from pr_dados"):
        check_pull_request_rows([sar_row(1), sar_row(9)], prs)
    with pytest.raises(ContractViolation, match="expected 2"):
        check_pull_request_rows([sar_row(1)], prs)


def test_the_module_window_check_rejects_repeated_keys_and_wrong_counts() -> None:
    windows = [module_window_row("a", 2), module_window_row("b", 2)]
    rows = [module_window_sar_row("a", 2), module_window_sar_row("b", 2)]

    check_module_window_rows(rows, windows)
    with pytest.raises(ContractViolation, match="repeated"):
        check_module_window_rows([rows[0], replace(rows[0])], windows)
    with pytest.raises(ContractViolation, match="expected 2"):
        check_module_window_rows(rows[:1], windows)
