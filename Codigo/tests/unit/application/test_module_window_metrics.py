import pytest

from revarq.application.module_window_metrics import module_window_metrics
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from tests.fakes.contract_builders import repo
from tests.fakes.module_window_builders import module_window_row
from tests.fakes.pr_edge_builders import failed_pr_edge_row, pr_edge_row
from tests.fakes.sar_builders import sar_row

_LANGUAGES = {repo("o/r"): Language.PYTHON}


def _units() -> list[ModuleWindowRecord]:
    return [module_window_row("a", 2), module_window_row("b", 2), module_window_row("a", 3)]


def test_groups_the_sar_of_the_pull_requests_that_touched_the_module_in_the_window() -> None:
    sars = [
        sar_row(1, fixed_window=2, review_activity_score=0.2),
        sar_row(2, fixed_window=2, review_activity_score=0.6),
        sar_row(3, fixed_window=3, review_activity_score=0.9),
        sar_row(4, fixed_window=3, review_activity_score=0.1),
    ]
    edges = [
        pr_edge_row(1, touched_modules=("a", "b")),
        pr_edge_row(2, touched_modules=("a",)),
        pr_edge_row(3, touched_modules=("a",)),
        failed_pr_edge_row(4, touched_modules=("a",)),
    ]

    rows = module_window_metrics(sars, edges, _units(), _LANGUAGES)

    by_unit = {(r.module, r.window): r for r in rows}
    assert by_unit[("a", 2)].prs_count == 2
    assert by_unit[("a", 2)].mean_sar == pytest.approx(0.4)
    assert by_unit[("b", 2)].prs_count == 1
    assert by_unit[("b", 2)].mean_sar == pytest.approx(0.2)
    assert by_unit[("a", 3)].prs_count == 1  # o PR 4 tem pr_arestas com falha


def test_the_boundary_and_growth_columns_are_copied_from_modulo_janela() -> None:
    (row,) = module_window_metrics([], [], [module_window_row("a", 2)], _LANGUAGES)

    assert (row.boundary, row.previous_boundary, row.relative_growth) == (3, 2, 0.5)
    assert (row.absolute_growth, row.growth_per_30_days, row.language) == (1, 1.0, Language.PYTHON)


def test_a_module_without_pull_requests_has_no_sar() -> None:
    rows = module_window_metrics([], [], _units(), _LANGUAGES)

    assert all(r.prs_count == 0 and r.mean_sar is None and r.shrunk_sar is None for r in rows)


def test_shrinkage_matches_the_hand_calculation_over_the_units() -> None:
    # unidades: a@2 = [0, 2]/10, b@2 = [4]/10, a@3 = [4, 6, 8]/10 (números do teste de domínio)
    values = {1: 0.0, 2: 0.2, 3: 0.4, 4: 0.4, 5: 0.6, 6: 0.8}
    sars = [
        sar_row(i, fixed_window=2 if i <= 3 else 3, review_activity_score=v)
        for i, v in values.items()
    ]
    edges = [
        pr_edge_row(1, touched_modules=("a",)),
        pr_edge_row(2, touched_modules=("a",)),
        pr_edge_row(3, touched_modules=("b",)),
        pr_edge_row(4, touched_modules=("a",)),
        pr_edge_row(5, touched_modules=("a",)),
        pr_edge_row(6, touched_modules=("a",)),
    ]

    rows = module_window_metrics(sars, edges, _units(), _LANGUAGES)

    by_unit = {(r.module, r.window): r for r in rows}
    assert by_unit[("a", 2)].shrunk_sar == pytest.approx(0.4 + 42 / 53 * (0.1 - 0.4))
    assert by_unit[("b", 2)].shrunk_sar == pytest.approx(0.4)
    assert by_unit[("a", 3)].shrunk_sar == pytest.approx(0.4 + 63 / 74 * (0.6 - 0.4))


def test_the_rows_are_sorted_and_deterministic() -> None:
    first = module_window_metrics([], [], _units(), _LANGUAGES)
    second = module_window_metrics([], [], list(reversed(_units())), _LANGUAGES)

    assert first == second
    assert [(r.module, r.window) for r in first] == [("a", 2), ("a", 3), ("b", 2)]


def test_a_repository_without_language_is_an_error() -> None:
    with pytest.raises(ContractViolation, match="language"):
        module_window_metrics([], [], [module_window_row("a", 2)], {})


def test_status_enum_is_used_by_the_builders() -> None:
    assert pr_edge_row().status is PrEdgeStatus.OK
