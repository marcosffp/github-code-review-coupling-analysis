from dataclasses import replace
from typing import Any

from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.module_window_complete import ModuleWindowComplete
from tests.fakes.contract_builders import dataset
from tests.fakes.module_builders import module_row
from tests.fakes.module_window_builders import module_window_row
from tests.fakes.snapshot_edge_builders import edge_row, module_count_row

_NO_PREVIOUS: dict[str, Any] = {
    "previous_window": None,
    "previous_boundary": None,
    "relative_growth": None,
    "absolute_growth": None,
    "growth_per_30_days": None,
}


def _row(module: str, window: int, full_name: str = "o/r") -> ModuleWindowRecord:
    overrides = _NO_PREVIOUS if window == 1 else {}
    return module_window_row(module, window, full_name, **overrides)


def _contract(
    *, windows: tuple[int, ...] = (1, 2), with_rows: bool = True, full_name: str = "o/r"
) -> ContractDataset:
    names = ("a", "b")
    modules = tuple(module_row(name, full_name, root=f"src/{name}") for name in names)
    counts = tuple(module_count_row(n, 2, full_name, w) for w in windows for n in names)
    rows = tuple(_row(n, w, full_name) for w in windows for n in names)
    return dataset(
        modules=modules, snapshot_modules=counts, module_windows=rows if with_rows else ()
    )


def _messages(data: ContractDataset) -> list[str]:
    return [v.message for v in ModuleWindowComplete().check(data)]


def test_one_row_per_module_and_window_with_snapshot_passes() -> None:
    assert _messages(_contract()) == []


def test_a_repository_without_snapshot_data_needs_no_rows() -> None:
    assert _messages(dataset(modules=(module_row("a"),))) == []


def test_snapshot_edges_without_module_counts_do_not_define_a_window() -> None:
    data = dataset(modules=(module_row("a"),), snapshot_edges=(edge_row(window=3),))

    assert _messages(data) == []


def test_a_missing_row_is_reported_with_module_and_window() -> None:
    data = _contract()
    data = replace(data, module_windows=data.module_windows[1:])

    violations = ModuleWindowComplete().check(data)

    assert [(v.rule, v.file, v.key) for v in violations] == [
        ("module_window_complete", "modulo_janela.csv", "o__r")
    ]
    assert "W1" in violations[0].message
    assert "module a" in violations[0].message


def test_a_repository_with_snapshots_and_no_rows_reports_every_pair() -> None:
    assert len(_messages(_contract(with_rows=False))) == 4


def test_a_row_for_a_window_without_snapshot_is_reported() -> None:
    data = _contract(windows=(1,))
    data = replace(data, module_windows=(*data.module_windows, module_window_row("a", 2)))

    messages = _messages(data)

    assert len(messages) == 1
    assert "W2" in messages[0]


def test_a_row_for_a_module_outside_the_layout_is_reported() -> None:
    data = _contract(windows=(1,))
    data = replace(data, module_windows=(*data.module_windows, _row("zzz", 1)))

    messages = _messages(data)

    assert len(messages) == 1
    assert "zzz" in messages[0]


def test_repositories_are_checked_independently_and_reported_in_order() -> None:
    first = _contract(full_name="o/z", with_rows=False)
    second = _contract(full_name="o/a", with_rows=False)
    merged = replace(
        first,
        modules=first.modules + second.modules,
        snapshot_modules=first.snapshot_modules + second.snapshot_modules,
    )

    keys = [v.key for v in ModuleWindowComplete().check(merged)]

    assert keys == ["o__a"] * 4 + ["o__z"] * 4
