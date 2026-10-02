import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.module_layout import ModuleLayout


def test_longest_prefix_wins() -> None:
    layout = ModuleLayout({"core": "core", "core/api": "api"})

    assert layout.module_of("core/api/x.py") == "api"
    assert layout.module_of("core/other.py") == "core"


def test_similar_prefix_does_not_match() -> None:
    layout = ModuleLayout({"core": "core"})

    assert layout.module_of("core-utils/x.py") is None


def test_path_equal_to_root_matches() -> None:
    assert ModuleLayout({"core": "core"}).module_of("core") == "core"


def test_file_outside_any_root_is_none() -> None:
    assert ModuleLayout({"core": "core"}).module_of("docs/readme.md") is None


def test_dot_root_matches_everything() -> None:
    layout = ModuleLayout({".": "root", "core": "core"})

    assert layout.module_of("anything/x.py") == "root"
    assert layout.module_of("core/x.py") == "core"


def test_modules_are_sorted_and_distinct() -> None:
    layout = ModuleLayout({"b": "zeta", "a": "alpha", "c": "alpha"})

    assert layout.modules == ("alpha", "zeta")


@pytest.mark.parametrize("root", ["", "/abs", "core/"])
def test_invalid_roots_are_rejected(root: str) -> None:
    with pytest.raises(ContractViolation):
        ModuleLayout({root: "m"})


def test_wildcard_is_lowest_specificity_even_against_one_char_root() -> None:
    layout = ModuleLayout({".": "root", "a": "A"})

    assert layout.module_of("a/x.py") == "A"
    assert layout.module_of("b/x.py") == "root"


@pytest.mark.parametrize("root", ["a\\b", "a//b", "a/./b", "a/../b", "./a", "..", "a/.", "a/.."])
def test_non_canonical_roots_are_rejected(root: str) -> None:
    with pytest.raises(ContractViolation):
        ModuleLayout({root: "m"})


@pytest.mark.parametrize(
    "path", ["", "/a/x.py", "a\\x.py", "a//x.py", "a/./x.py", "a/../x.py", "./a/x.py", "."]
)
def test_non_canonical_paths_are_rejected(path: str) -> None:
    with pytest.raises(ContractViolation):
        ModuleLayout({"a": "A"}).module_of(path)


@pytest.mark.parametrize("name", ["", "   "])
def test_blank_module_names_are_rejected(name: str) -> None:
    with pytest.raises(ContractViolation):
        ModuleLayout({"a": name})


def test_layout_is_hashable_and_equal_layouts_hash_equal() -> None:
    first = ModuleLayout({"a": "A", "b": "B"})
    second = ModuleLayout({"b": "B", "a": "A"})

    assert first == second
    assert hash(first) == hash(second)


def test_roots_are_immutable_copy() -> None:
    source = {"core": "core"}
    layout = ModuleLayout(source)
    source["x"] = "x"

    assert "x" not in layout.roots
    with pytest.raises(TypeError):
        layout.roots["y"] = "y"  # type: ignore[index]


def test_path_with_surrounding_whitespace_is_a_valid_file_name() -> None:
    layout = ModuleLayout({"core": "core", ".": "root"})

    assert layout.module_of(" foo.py") == "root"
    assert layout.module_of("core/ foo.py ") == "core"
