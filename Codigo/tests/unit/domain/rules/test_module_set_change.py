from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.rules.module_set_change import creates_or_removes_modules, modules_present


def _layout() -> FrozenLayout:
    return FrozenLayout(
        Language.PYTHON,
        scope=("pkg",),
        modules=(
            FrozenModule("core", "pkg", ModuleRule.PYTHON_CORE),
            FrozenModule("pkg.api", "pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
            FrozenModule("pkg.ui", "pkg/ui", ModuleRule.PYTHON_SUBPACKAGE),
        ),
    )


_BEFORE = ["pkg/a.py", "pkg/api/x.py"]


def test_modules_present_are_the_modules_with_a_production_file() -> None:
    assert modules_present(_layout(), [*_BEFORE, "pkg/ui/tests/t.py"]) == {"core", "pkg.api"}


def test_adding_the_first_production_file_of_a_module_creates_it() -> None:
    assert creates_or_removes_modules(_layout(), _BEFORE, [*_BEFORE, "pkg/ui/w.py"])


def test_removing_the_last_production_file_of_a_module_removes_it() -> None:
    assert creates_or_removes_modules(_layout(), _BEFORE, ["pkg/a.py"])


def test_adding_a_file_to_an_existing_module_changes_nothing() -> None:
    assert not creates_or_removes_modules(_layout(), _BEFORE, [*_BEFORE, "pkg/api/y.py"])


def test_a_file_that_is_not_production_does_not_create_a_module() -> None:
    assert not creates_or_removes_modules(_layout(), _BEFORE, [*_BEFORE, "pkg/ui/test_w.py"])


def test_removing_a_file_but_not_the_last_one_changes_nothing() -> None:
    before = [*_BEFORE, "pkg/api/y.py"]

    assert not creates_or_removes_modules(_layout(), before, _BEFORE)


def test_a_rename_between_modules_creates_and_removes() -> None:
    assert creates_or_removes_modules(_layout(), _BEFORE, ["pkg/a.py", "pkg/ui/x.py"])
