import pytest

from revarq.domain.rules.python_production_files import (
    PythonProductionFiles,
    is_excluded_directory,
)


@pytest.mark.parametrize(
    "path",
    ["src/requests/api.py", "requests/__init__.py", "src/pkg/contest.py", "src/pkg/latest.py"],
)
def test_production_paths(path: str) -> None:
    assert PythonProductionFiles().is_production(path)


@pytest.mark.parametrize(
    "path",
    [
        "tests/test_api.py",
        "src/pkg/test_x.py",
        "pkg/x_test.py",
        "conftest.py",
        "setup.py",
        "docs/conf.py",
        "README.rst",
        "pkg/tests/helpers.py",
        "pkg/test/helpers.py",
        "pkg/testing/helpers.py",
        "examples/demo.py",
        "benchmarks/bench.py",
        "pkg/conftest.py",
        "noxfile.py",
        "pkg/tests.py",
        "pkg/test.py",
        "pkg/api_tests.py",
        "tests.py",
        "pkg/mod.pyi",
    ],
)
def test_non_production_paths(path: str) -> None:
    assert not PythonProductionFiles().is_production(path)


@pytest.mark.parametrize(
    "name", ["tests", "test", "testing", "docs", "examples", "benchmarks", "Tests", "DOCS"]
)
def test_excluded_directory_names_ignore_case(name: str) -> None:
    assert is_excluded_directory(name)


@pytest.mark.parametrize("name", ["django", "contest", "src", ""])
def test_regular_directory_names_are_not_excluded(name: str) -> None:
    assert not is_excluded_directory(name)
