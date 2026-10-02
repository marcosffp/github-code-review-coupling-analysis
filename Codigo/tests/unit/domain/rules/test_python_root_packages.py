import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.rules.python_root_packages import (
    PythonPackage,
    direct_subpackages,
    python_root_packages,
)


def test_flat_layout() -> None:
    files = ["django/__init__.py", "django/db/__init__.py", "setup.py"]

    assert python_root_packages(files) == (PythonPackage("django", "django"),)


def test_src_layout() -> None:
    files = ["src/pkg/__init__.py", "src/pkg/a.py"]

    assert python_root_packages(files) == (PythonPackage("pkg", "src/pkg"),)


def test_folder_without_init_is_ignored() -> None:
    files = ["scripts/run.py", "pkg/__init__.py", "src/loose/a.py"]

    assert python_root_packages(files) == (PythonPackage("pkg", "pkg"),)


@pytest.mark.parametrize("name", ["tests", "test", "testing", "docs", "examples", "benchmarks"])
def test_excluded_folders_are_ignored(name: str) -> None:
    files = [f"{name}/__init__.py", f"src/{name}/__init__.py", "pkg/__init__.py"]

    assert python_root_packages(files) == (PythonPackage("pkg", "pkg"),)


def test_several_packages_are_sorted_by_name() -> None:
    files = ["zeta/__init__.py", "src/alpha/__init__.py", "mid/__init__.py"]

    assert python_root_packages(files) == (
        PythonPackage("alpha", "src/alpha"),
        PythonPackage("mid", "mid"),
        PythonPackage("zeta", "zeta"),
    )


def test_only_top_level_inits_define_root_packages() -> None:
    files = ["pkg/__init__.py", "pkg/sub/__init__.py", "other/deep/pkg2/__init__.py"]

    assert python_root_packages(files) == (PythonPackage("pkg", "pkg"),)


def test_name_collision_between_root_and_src_is_rejected() -> None:
    files = ["pkg/__init__.py", "src/pkg/__init__.py"]

    with pytest.raises(ContractViolation, match="pkg"):
        python_root_packages(files)


def test_no_files_gives_no_packages() -> None:
    assert python_root_packages([]) == ()


def test_direct_subpackages_exclude_grandchildren() -> None:
    files = [
        "django/__init__.py",
        "django/db/__init__.py",
        "django/db/models/__init__.py",
        "django/apps/__init__.py",
        "django/loose/a.py",
    ]

    result = direct_subpackages(PythonPackage("django", "django"), files)

    assert result == (
        PythonPackage("django.apps", "django/apps"),
        PythonPackage("django.db", "django/db"),
    )


def test_direct_subpackages_of_src_package() -> None:
    files = ["src/pkg/__init__.py", "src/pkg/core/__init__.py", "src/other/core/__init__.py"]

    result = direct_subpackages(PythonPackage("pkg", "src/pkg"), files)

    assert result == (PythonPackage("pkg.core", "src/pkg/core"),)


def test_direct_subpackages_of_leaf_package_is_empty() -> None:
    files = ["pkg/__init__.py", "pkg/a.py"]

    assert direct_subpackages(PythonPackage("pkg", "pkg"), files) == ()


@pytest.mark.parametrize(("name", "path"), [("", "pkg"), ("pkg", "/pkg"), ("pkg", "a//b")])
def test_package_rejects_invalid_fields(name: str, path: str) -> None:
    with pytest.raises(ContractViolation):
        PythonPackage(name, path)


def test_src_init_is_not_a_root_package_when_src_has_packages() -> None:
    files = ["src/__init__.py", "src/pkg/__init__.py", "src/pkg/sub/__init__.py"]

    assert python_root_packages(files) == (PythonPackage("pkg", "src/pkg"),)


def test_src_init_alone_is_a_root_package() -> None:
    assert python_root_packages(["src/__init__.py"]) == (PythonPackage("src", "src"),)


@pytest.mark.parametrize("name", ["my-pkg", ".hidden", "1x", "class", "a b"])
def test_non_identifier_or_keyword_names_are_not_root_packages(name: str) -> None:
    files = [f"{name}/__init__.py", f"src/{name}/__init__.py", "pkg/__init__.py"]

    assert python_root_packages(files) == (PythonPackage("pkg", "pkg"),)


def test_excluded_names_are_case_insensitive() -> None:
    files = ["Tests/__init__.py", "src/DOCS/__init__.py", "pkg/__init__.py"]

    assert python_root_packages(files) == (PythonPackage("pkg", "pkg"),)


def test_direct_subpackages_require_identifier_names() -> None:
    files = [
        "pkg/a-b/__init__.py",
        "pkg/1x/__init__.py",
        "pkg/def/__init__.py",
        "pkg/ok/__init__.py",
    ]

    assert direct_subpackages(PythonPackage("pkg", "pkg"), files) == (
        PythonPackage("pkg.ok", "pkg/ok"),
    )


def test_direct_subpackages_keep_excluded_names_for_production_layout() -> None:
    files = ["pkg/tests/__init__.py", "pkg/core/__init__.py"]

    assert direct_subpackages(PythonPackage("pkg", "pkg"), files) == (
        PythonPackage("pkg.core", "pkg/core"),
        PythonPackage("pkg.tests", "pkg/tests"),
    )
