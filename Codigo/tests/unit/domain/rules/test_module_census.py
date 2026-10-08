from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.rules.module_census import census_of


def _layout() -> FrozenLayout:
    return FrozenLayout(
        Language.PYTHON,
        scope=("pkg",),
        modules=(
            FrozenModule("core", "pkg", ModuleRule.PYTHON_CORE),
            FrozenModule("pkg.api", "pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
            FrozenModule("pkg.empty", "pkg/empty", ModuleRule.PYTHON_SUBPACKAGE),
        ),
    )


def test_counts_production_files_per_module() -> None:
    census = census_of(
        _layout(),
        ["pkg/a.py", "pkg/b.py", "pkg/api/x.py", "pkg/api/tests/t.py", "docs/c.py", "setup.py"],
    )

    assert dict(census.file_counts) == {"core": 2, "pkg.api": 1, "pkg.empty": 0}
    assert census.production_files == 3
    assert census.unowned_files == 0


def test_the_largest_share_is_a_fraction_of_the_files_in_scope() -> None:
    census = census_of(_layout(), ["pkg/a.py", "pkg/b.py", "pkg/c.py", "pkg/api/x.py"])

    assert census.largest_share == 0.75


def test_no_files_gives_no_share() -> None:
    census = census_of(_layout(), [])

    assert census.largest_share is None
    assert census.production_files == 0


def test_a_production_file_in_scope_without_owner_is_counted_as_unowned() -> None:
    layout = FrozenLayout(
        Language.PYTHON,
        scope=("pkg",),
        modules=(FrozenModule("pkg.api", "pkg/api", ModuleRule.PYTHON_SUBPACKAGE),),
    )

    census = census_of(layout, ["pkg/api/x.py", "pkg/loose.py"])

    assert census.production_files == 2
    assert census.unowned_files == 1
    assert dict(census.file_counts) == {"pkg.api": 1}


def test_the_files_outside_the_scope_are_ignored() -> None:
    census = census_of(_layout(), ["tools/gen.py", "pkg/a.py"])

    assert census.production_files == 1
