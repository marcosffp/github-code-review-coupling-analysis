from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.rules.production_layout import production_layout
from revarq.domain.rules.python_production_files import PythonProductionFiles

_CLASSIFIER = PythonProductionFiles()


def test_module_with_only_tests_is_dropped() -> None:
    layout = ModuleLayout({"core": "core", "core/tests": "core-tests"})
    files = ["core/a.py", "core/tests/test_a.py"]

    result = production_layout(layout, files, _CLASSIFIER)

    assert dict(result.roots) == {"core": "core"}


def test_module_with_one_production_file_stays() -> None:
    layout = ModuleLayout({"core": "core", "api": "api"})

    result = production_layout(layout, ["core/a.py", "api/b.py"], _CLASSIFIER)

    assert dict(result.roots) == {"core": "core", "api": "api"}


def test_module_with_many_roots_stays_if_any_root_has_production() -> None:
    layout = ModuleLayout({"a": "m", "b": "m"})

    result = production_layout(layout, ["a/tests/test_x.py", "b/x.py"], _CLASSIFIER)

    assert dict(result.roots) == {"a": "m", "b": "m"}


def test_module_without_any_file_is_dropped() -> None:
    layout = ModuleLayout({"core": "core", "empty": "empty"})

    result = production_layout(layout, ["core/a.py"], _CLASSIFIER)

    assert dict(result.roots) == {"core": "core"}


def test_non_production_files_do_not_count() -> None:
    layout = ModuleLayout({"core": "core"})

    result = production_layout(layout, ["core/README.md"], _CLASSIFIER)

    assert dict(result.roots) == {}


def test_wildcard_root_module_counts_files_not_claimed_by_other_roots() -> None:
    layout = ModuleLayout({".": "<root>", "core": "core"})

    result = production_layout(layout, ["core/a.py", "setup_tools.py"], _CLASSIFIER)

    assert dict(result.roots) == {".": "<root>", "core": "core"}


def test_empty_layout_stays_empty() -> None:
    result = production_layout(ModuleLayout({}), ["a.py"], _CLASSIFIER)

    assert dict(result.roots) == {}


def test_accepts_one_shot_iterable_of_files() -> None:
    layout = ModuleLayout({"core": "core"})

    result = production_layout(layout, iter(["core/a.py"]), _CLASSIFIER)

    assert dict(result.roots) == {"core": "core"}
