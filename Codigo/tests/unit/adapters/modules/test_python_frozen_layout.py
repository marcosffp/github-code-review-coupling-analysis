import random
from pathlib import Path

from revarq.adapters.modules.python_frozen_layout import PythonFrozenLayout
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.module_rule import ModuleRule
from tests.fakes.tree_builders import git_tree, needs_git, plain_tree

_SRC_PROJECT = (
    "pyproject.toml",
    "setup.py",
    "src/pkg/__init__.py",
    "src/pkg/cli.py",
    "src/pkg/api/__init__.py",
    "src/pkg/api/views.py",
    "src/pkg/api/v1/routes.py",
    "src/pkg/db/__init__.py",
    "src/pkg/db/models.py",
    "src/pkg/api/tests/__init__.py",
    "src/pkg/api/tests/test_views.py",
    "tests/test_cli.py",
    "docs/conf.py",
    "examples/demo.py",
    "scripts/release.py",
)


def _build(root: Path, files: tuple[str, ...]) -> FrozenLayout:
    return PythonFrozenLayout().build(root, files)


def _roots(layout: FrozenLayout) -> dict[str, str]:
    return {module.name: module.root for module in layout.modules}


def test_src_layout_has_core_and_one_module_per_first_level_subpackage(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _SRC_PROJECT))

    assert _roots(layout) == {
        "core": "src/pkg",
        "pkg.api": "src/pkg/api",
        "pkg.db": "src/pkg/db",
    }
    assert layout.scope == ("src/pkg",)


def test_each_file_has_a_single_owner(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _SRC_PROJECT))

    assert layout.module_of("src/pkg/cli.py") == "core"
    assert layout.module_of("src/pkg/api/views.py") == "pkg.api"
    assert layout.module_of("src/pkg/api/v1/routes.py") == "pkg.api"
    assert layout.module_of("src/pkg/db/models.py") == "pkg.db"


def test_tests_docs_examples_and_scripts_have_no_module(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _SRC_PROJECT))

    for path in (
        "src/pkg/api/tests/test_views.py",
        "tests/test_cli.py",
        "docs/conf.py",
        "examples/demo.py",
        "scripts/release.py",
        "setup.py",
    ):
        assert layout.module_of(path) is None, path


def test_the_flat_layout_is_the_same_without_src(tmp_path: Path) -> None:
    files = plain_tree(
        tmp_path, ["pkg/__init__.py", "pkg/util.py", "pkg/net/__init__.py", "pkg/net/http.py"]
    )

    layout = _build(tmp_path, files)

    assert _roots(layout) == {"core": "pkg", "pkg.net": "pkg/net"}


def test_loose_files_alone_form_core(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, ["pkg/__init__.py", "pkg/a.py", "pkg/b.py"]))

    assert _roots(layout) == {"core": "pkg"}
    assert layout.modules[0].rule is ModuleRule.PYTHON_CORE


def test_a_subpackage_with_only_tests_is_not_a_module(tmp_path: Path) -> None:
    files = plain_tree(
        tmp_path,
        ["pkg/__init__.py", "pkg/a.py", "pkg/testing/__init__.py", "pkg/testing/helpers.py"],
    )

    assert _roots(_build(tmp_path, files)) == {"core": "pkg"}


def test_a_file_in_a_folder_without_init_belongs_to_core(tmp_path: Path) -> None:
    files = plain_tree(tmp_path, ["pkg/__init__.py", "pkg/data/loader.py"])

    layout = _build(tmp_path, files)

    assert layout.module_of("pkg/data/loader.py") == "core"


def test_several_root_packages_name_their_loose_module_after_the_package(tmp_path: Path) -> None:
    files = plain_tree(
        tmp_path,
        [
            "alpha/__init__.py",
            "alpha/a.py",
            "alpha/sub/__init__.py",
            "alpha/sub/s.py",
            "beta/__init__.py",
            "beta/b.py",
        ],
    )

    layout = _build(tmp_path, files)

    assert _roots(layout) == {"alpha": "alpha", "alpha.sub": "alpha/sub", "beta": "beta"}
    assert layout.scope == ("alpha", "beta")


def test_a_repository_without_a_package_has_no_modules(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, ["main.py", "lib/helper.py"]))

    assert layout.modules == ()
    assert layout.module_of("main.py") is None


def test_the_result_does_not_depend_on_the_order_of_the_files(tmp_path: Path) -> None:
    files = list(plain_tree(tmp_path, _SRC_PROJECT))
    shuffled = files.copy()
    random.Random(7).shuffle(shuffled)

    assert _build(tmp_path, tuple(files)) == _build(tmp_path, tuple(shuffled))


def test_the_rules_are_recorded_on_each_module(tmp_path: Path) -> None:
    layout = _build(tmp_path, plain_tree(tmp_path, _SRC_PROJECT))

    assert {module.name: module.rule for module in layout.modules} == {
        "core": ModuleRule.PYTHON_CORE,
        "pkg.api": ModuleRule.PYTHON_SUBPACKAGE,
        "pkg.db": ModuleRule.PYTHON_SUBPACKAGE,
    }


@needs_git
def test_a_real_git_repository_gives_the_same_layout(tmp_path: Path) -> None:
    files = git_tree(tmp_path / "repo", _SRC_PROJECT)

    layout = _build(tmp_path / "repo", files)

    assert _roots(layout) == {
        "core": "src/pkg",
        "pkg.api": "src/pkg/api",
        "pkg.db": "src/pkg/db",
    }
