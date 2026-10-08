from revarq.domain.models.import_edges import OutEdges, Unresolved, UnresolvedKind
from revarq.domain.rules.python_import_resolver import PythonImportResolver

_FILES = (
    "pkg/__init__.py",
    "pkg/core.py",
    "pkg/util.py",
    "pkg/sub/__init__.py",
    "pkg/sub/mod.py",
    "pkg/sub/other.py",
    "other/__init__.py",
    "other/thing.py",
    "tests/test_pkg.py",
    "scripts/run.py",
)


def _resolve(path: str, source: str, files: tuple[str, ...] = _FILES) -> OutEdges:
    return PythonImportResolver(files).out_edges(path, source)


def test_absolute_import_of_a_module() -> None:
    result = _resolve("pkg/core.py", "import pkg.util\n")

    assert result.targets == ("pkg/util.py",)


def test_absolute_import_of_a_package_points_to_its_init() -> None:
    result = _resolve("pkg/core.py", "import pkg.sub\n")

    assert result.targets == ("pkg/sub/__init__.py",)


def test_import_of_a_name_inside_a_module_points_to_the_module() -> None:
    result = _resolve("pkg/core.py", "import pkg.util.helper\n")

    assert result.targets == ("pkg/util.py",)


def test_from_import_of_a_submodule_points_to_it() -> None:
    result = _resolve("pkg/core.py", "from pkg.sub import mod\n")

    assert result.targets == ("pkg/sub/mod.py",)


def test_from_import_of_a_name_points_to_the_package_init() -> None:
    result = _resolve("pkg/core.py", "from pkg.sub import something\n")

    assert result.targets == ("pkg/sub/__init__.py",)


def test_from_import_mixes_submodules_and_names() -> None:
    result = _resolve("pkg/core.py", "from pkg.sub import mod, other, thing\n")

    assert result.targets == ("pkg/sub/__init__.py", "pkg/sub/mod.py", "pkg/sub/other.py")


def test_star_import_points_to_the_module() -> None:
    result = _resolve("pkg/core.py", "from pkg.util import *\n")

    assert result.targets == ("pkg/util.py",)


def test_relative_import_from_a_module() -> None:
    result = _resolve("pkg/sub/mod.py", "from . import other\nfrom .. import util\n")

    assert result.targets == ("pkg/sub/other.py", "pkg/util.py")


def test_relative_import_from_an_init_is_relative_to_its_own_package() -> None:
    result = _resolve("pkg/sub/__init__.py", "from .mod import x\nfrom . import other\n")

    assert result.targets == ("pkg/sub/mod.py", "pkg/sub/other.py")


def test_from_dot_import_name_that_is_not_a_module_points_to_the_package() -> None:
    result = _resolve("pkg/sub/mod.py", "from . import not_a_module\n")

    assert result.targets == ("pkg/sub/__init__.py",)


def test_relative_import_above_the_root_is_unresolved() -> None:
    result = _resolve("pkg/core.py", "from ... import x\n")

    assert result.targets == ()
    assert result.unresolved == (Unresolved(UnresolvedKind.WORKSPACE, "..."),)


def test_imports_inside_functions_try_and_type_checking_are_found() -> None:
    source = (
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        "    from pkg.util import X\n"
        "try:\n"
        "    import other.thing\n"
        "except ImportError:\n"
        "    pass\n"
        "def f():\n"
        "    from pkg.sub import mod\n"
    )

    result = _resolve("pkg/core.py", source)

    assert result.targets == ("other/thing.py", "pkg/sub/mod.py", "pkg/util.py")


def test_stdlib_and_third_party_imports_are_ignored() -> None:
    result = _resolve("pkg/core.py", "import os\nimport requests\nfrom json import loads\n")

    assert result.targets == ()
    assert result.unresolved == ()


def test_missing_module_of_a_root_package_is_trimmed_to_the_deepest_known_module() -> None:
    result = _resolve("pkg/core.py", "import pkg.missing.deep\nfrom pkg.gone import y\n")

    assert result.targets == ("pkg/__init__.py",)
    assert result.unresolved == ()


def test_self_import_is_not_an_edge() -> None:
    result = _resolve("pkg/core.py", "import pkg.core\nfrom pkg import core\n")

    assert result.targets == ()


def test_source_outside_any_root_package_has_no_edges() -> None:
    result = _resolve("scripts/run.py", "import pkg.core\n")

    assert result.targets == ()
    assert result.error is None


def test_src_layout_packages_are_supported() -> None:
    files = ("src/app/__init__.py", "src/app/a.py", "src/app/b.py")

    result = _resolve("src/app/a.py", "from app import b\nfrom . import b as c\n", files)

    assert result.targets == ("src/app/b.py",)


def test_syntax_error_is_reported_without_raising() -> None:
    result = _resolve("pkg/core.py", "print 'python 2'\n")

    assert result.targets == ()
    assert result.error is not None
    assert result.error.startswith("syntax error")


def test_null_bytes_are_reported_without_raising() -> None:
    result = _resolve("pkg/core.py", "import pkg.util\0\n")

    assert result.error is not None


def test_bytes_with_an_encoding_declaration_are_accepted() -> None:
    source = "# -*- coding: latin-1 -*-\nimport pkg.util  # caf\xe9\n".encode("latin-1")

    result = PythonImportResolver(_FILES).out_edges("pkg/core.py", source)

    assert result.targets == ("pkg/util.py",)


def test_the_resolver_knows_which_files_are_modules() -> None:
    resolver = PythonImportResolver(_FILES)

    assert resolver.is_source("pkg/core.py")
    assert not resolver.is_source("scripts/run.py")
    assert not resolver.is_source("pkg/data.json")
