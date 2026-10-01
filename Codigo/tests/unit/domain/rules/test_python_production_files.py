import pytest

from revarq.domain.rules.python_production_files import PythonProductionFiles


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
