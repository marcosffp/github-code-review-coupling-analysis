import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule


def _python_layout() -> FrozenLayout:
    return FrozenLayout(
        Language.PYTHON,
        scope=("src/pkg",),
        modules=(
            FrozenModule("pkg.api", "src/pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
            FrozenModule("core", "src/pkg", ModuleRule.PYTHON_CORE),
        ),
    )


def test_the_most_specific_module_owns_the_file() -> None:
    layout = _python_layout()

    assert layout.module_of("src/pkg/api/views.py") == "pkg.api"
    assert layout.module_of("src/pkg/api/deep/more.py") == "pkg.api"
    assert layout.module_of("src/pkg/loose.py") == "core"


def test_the_container_keeps_only_what_the_submodules_do_not_own() -> None:
    layout = _python_layout()

    assert layout.module_of("src/pkg/api/views.py") != layout.module_of("src/pkg/loose.py")


@pytest.mark.parametrize(
    "path",
    [
        "src/pkg/api/tests/test_views.py",
        "src/pkg/test_loose.py",
        "src/pkg/_vendor/lib.py",
        "src/pkg/api/README.md",
        "docs/conf.py",
        "setup.py",
        "other/outside.py",
    ],
)
def test_files_that_are_not_production_or_are_outside_have_no_module(path: str) -> None:
    assert _python_layout().module_of(path) is None


def test_modules_are_sorted_by_name_whatever_the_input_order() -> None:
    assert [module.name for module in _python_layout().modules] == ["core", "pkg.api"]


def test_equal_layouts_are_equal_and_hashable() -> None:
    assert _python_layout() == _python_layout()
    assert hash(_python_layout()) == hash(_python_layout())


def test_names_must_be_unique() -> None:
    with pytest.raises(ContractViolation, match="duplicated module name"):
        FrozenLayout(
            Language.PYTHON,
            scope=("p",),
            modules=(
                FrozenModule("a", "p/a", ModuleRule.PYTHON_SUBPACKAGE),
                FrozenModule("a", "p/b", ModuleRule.PYTHON_SUBPACKAGE),
            ),
        )


def test_roots_must_be_unique() -> None:
    with pytest.raises(ContractViolation, match="duplicated module root"):
        FrozenLayout(
            Language.PYTHON,
            scope=("p",),
            modules=(
                FrozenModule("a", "p/a", ModuleRule.PYTHON_SUBPACKAGE),
                FrozenModule("b", "p/a", ModuleRule.PYTHON_SUBPACKAGE),
            ),
        )


@pytest.mark.parametrize("root", [".", "/abs", "a//b", ""])
def test_a_module_root_must_be_a_canonical_relative_path(root: str) -> None:
    with pytest.raises(ContractViolation):
        FrozenModule("m", root, ModuleRule.PYTHON_SUBPACKAGE)


def test_a_module_name_must_not_be_blank() -> None:
    with pytest.raises(ContractViolation):
        FrozenModule(" ", "a", ModuleRule.TS_WORKSPACE_PACKAGE)


def test_the_empty_layout_owns_nothing() -> None:
    layout = FrozenLayout(Language.TYPESCRIPT, scope=(), modules=())

    assert layout.module_of("src/a.ts") is None
    assert layout.modules == ()
