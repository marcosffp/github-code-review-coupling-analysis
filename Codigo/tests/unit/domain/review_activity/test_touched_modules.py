from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.review_activity.touched_modules import touched_modules
from revarq.domain.rules.python_production_files import PythonProductionFiles
from tests.fakes.builders import changed_file, pull_request

_LAYOUT = ModuleLayout({"src/core": "core", "src/api": "api"})
_PRODUCTION = PythonProductionFiles()


def _modules(*paths: str) -> tuple[str, ...]:
    pr = pull_request(files=[changed_file(path) for path in paths])
    return touched_modules(pr, _LAYOUT, _PRODUCTION)


def test_two_production_files_in_the_same_module_give_one() -> None:
    assert _modules("src/core/a.py", "src/core/b.py") == ("core",)


def test_result_is_sorted_and_deduplicated() -> None:
    assert _modules("src/core/a.py", "src/api/b.py", "src/core/c.py") == ("api", "core")


def test_test_file_is_ignored() -> None:
    assert _modules("src/core/test_a.py") == ()


def test_file_outside_any_module_is_ignored() -> None:
    assert _modules("scripts/build.py") == ()


def test_pull_request_without_files_touches_nothing() -> None:
    assert _modules() == ()
