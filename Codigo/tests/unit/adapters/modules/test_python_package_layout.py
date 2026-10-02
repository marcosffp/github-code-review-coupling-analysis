from pathlib import Path

import pytest

from revarq.adapters.modules.python_package_layout import PythonPackageLayout
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.module_layout import ModuleLayout


def _detect(*files: str) -> ModuleLayout:
    return PythonPackageLayout().detect(Path("/nonexistent"), tuple(files))


def test_single_package_with_subpackages() -> None:
    layout = _detect(
        "django/__init__.py",
        "django/shortcuts.py",
        "django/db/__init__.py",
        "django/db/models/__init__.py",
        "django/http/__init__.py",
    )

    assert dict(layout.roots) == {
        "django": "django",
        "django/db": "django.db",
        "django/http": "django.http",
    }
    assert layout.module_of("django/shortcuts.py") == "django"
    assert layout.module_of("django/db/models/query.py") == "django.db"


def test_single_package_without_subpackages() -> None:
    layout = _detect("pkg/__init__.py", "pkg/a.py")

    assert dict(layout.roots) == {"pkg": "pkg"}


def test_src_layout() -> None:
    layout = _detect(
        "src/__init__.py",
        "src/app/__init__.py",
        "src/app/core/__init__.py",
        "src/app/core/x.py",
    )

    assert dict(layout.roots) == {"src/app": "app", "src/app/core": "app.core"}
    assert layout.module_of("src/app/core/x.py") == "app.core"


def test_several_root_packages_are_one_module_each() -> None:
    layout = _detect(
        "alpha/__init__.py",
        "alpha/sub/__init__.py",
        "beta/__init__.py",
        "setup.py",
    )

    assert dict(layout.roots) == {"alpha": "alpha", "beta": "beta"}
    assert layout.module_of("alpha/sub/x.py") == "alpha"


def test_no_package_gives_empty_layout() -> None:
    layout = _detect("setup.py", "scripts/run.py")

    assert dict(layout.roots) == {}
    assert layout.modules == ()


def test_duplicate_root_package_names_are_a_permanent_error() -> None:
    with pytest.raises(PermanentError, match="duplicate root package") as raised:
        _detect("pkg/__init__.py", "src/pkg/__init__.py")

    assert isinstance(raised.value.__cause__, ContractViolation)


def test_non_identifier_subpackages_are_ignored() -> None:
    layout = _detect("pkg/__init__.py", "pkg/my-dir/__init__.py", "pkg/ok/__init__.py")

    assert dict(layout.roots) == {"pkg": "pkg", "pkg/ok": "pkg.ok"}
