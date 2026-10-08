from dataclasses import replace

from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.validation.modules_cover_the_layout import ModulesCoverTheLayout
from revarq.domain.validation.no_container_module import NoContainerModule
from tests.fakes.contract_builders import dataset, valid_dataset
from tests.fakes.module_builders import consistent_modules, module_row, module_summary


def test_a_consistent_layout_passes_both_rules() -> None:
    modules, summaries = consistent_modules()
    data = dataset(modules=modules, module_summaries=summaries)

    assert ModulesCoverTheLayout().check(data) == []
    assert NoContainerModule().check(data) == []


def test_a_dataset_without_modules_passes_both_rules() -> None:
    assert ModulesCoverTheLayout().check(valid_dataset()) == []
    assert NoContainerModule().check(valid_dataset()) == []


def test_the_codes_are_the_task_names() -> None:
    assert ModulesCoverTheLayout.code == "modules_cover_the_layout"
    assert NoContainerModule.code == "no_container_module"


def test_a_production_file_without_owner_is_a_violation() -> None:
    modules, _ = consistent_modules()
    summary = module_summary(production_files=6, unowned_files=1)

    violations = ModulesCoverTheLayout().check(
        dataset(modules=modules, module_summaries=(summary,))
    )

    assert [v.key for v in violations] == ["o__r"]
    assert violations[0].file == "modulos_resumo.csv"
    assert "1 production file(s) without a module" in violations[0].message


def test_module_counts_that_do_not_add_up_are_a_violation() -> None:
    modules, _ = consistent_modules()
    summary = module_summary(production_files=9)

    violations = ModulesCoverTheLayout().check(
        dataset(modules=modules, module_summaries=(summary,))
    )

    assert len(violations) == 1
    assert "5 file(s) in the modules but 9 production file(s)" in violations[0].message


def test_the_module_count_must_match_the_module_rows() -> None:
    modules, _ = consistent_modules()
    summary = module_summary(module_count=3)

    violations = ModulesCoverTheLayout().check(
        dataset(modules=modules, module_summaries=(summary,))
    )

    assert len(violations) == 1
    assert "3 module(s) in the summary but 2 row(s)" in violations[0].message


def test_modules_without_a_summary_are_a_violation() -> None:
    modules, _ = consistent_modules()

    violations = ModulesCoverTheLayout().check(dataset(modules=modules))

    assert [v.file for v in violations] == ["modulos.csv"]


def test_a_summary_with_no_modules_and_no_files_is_fine() -> None:
    summary = module_summary(module_count=0, production_files=0, largest_share=None)

    assert ModulesCoverTheLayout().check(dataset(module_summaries=(summary,))) == []


def test_each_repository_is_checked_on_its_own() -> None:
    modules, summaries = consistent_modules("o/r")
    other_modules, other_summaries = consistent_modules("a/b")
    broken = replace(other_summaries[0], production_files=7, unowned_files=2)

    violations = ModulesCoverTheLayout().check(
        dataset(modules=modules + other_modules, module_summaries=(*summaries, broken))
    )

    assert [v.key for v in violations] == ["a__b"]


def test_a_module_that_contains_another_one_is_a_violation_unless_it_is_core() -> None:
    inner = module_row(
        "packages/a/inner",
        root="packages/a/inner",
        rule=ModuleRule.TS_WORKSPACE_PACKAGE,
    )
    outer = module_row("packages/a", root="packages/a", rule=ModuleRule.TS_WORKSPACE_PACKAGE)

    violations = NoContainerModule().check(dataset(modules=(inner, outer)))

    assert [(v.key, v.file) for v in violations] == [("o__r:packages/a", "modulos.csv")]


def test_core_may_contain_the_other_modules() -> None:
    modules, _ = consistent_modules()

    assert NoContainerModule().check(dataset(modules=modules)) == []


def test_a_root_that_only_shares_a_text_prefix_is_not_a_container() -> None:
    first = module_row("src/a", root="src/a", rule=ModuleRule.TS_SRC_DIRECTORY)
    second = module_row("src/ab", root="src/ab", rule=ModuleRule.TS_SRC_DIRECTORY)

    assert NoContainerModule().check(dataset(modules=(first, second))) == []
