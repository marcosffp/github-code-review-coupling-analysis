import pytest

from revarq.domain.validation.edge_paths_are_relative import EdgePathsAreRelative
from revarq.domain.validation.validation_report import ValidationReport
from tests.fakes.contract_builders import dataset, edge, sha


def test_code() -> None:
    assert EdgePathsAreRelative.code == "edge_paths_are_relative"


@pytest.mark.parametrize(
    "path",
    ["src/a.py", "a.py", "src/a..b.py", "src/..hidden/x.py", "./src/a.py", "dir\\a.py"],
)
def test_relative_paths_are_valid(path: str) -> None:
    data = dataset(edges=(edge(source_file=path, target_file=path),))

    assert EdgePathsAreRelative().check(data) == []


@pytest.mark.parametrize(
    "path",
    [
        "/src/a.py",
        "\\src\\a.py",
        "C:/src/a.py",
        "c:\\src\\a.py",
        "D:a.py",
        "../a.py",
        "src/../a.py",
        "src/..",
        "src\\..\\a.py",
        "..",
        "",
        "  ",
        " src/a.py",
        "src/a.py ",
        "src/a.py\n",
        "~/src/a.py",
        "~user/a.py",
        "https://host/a.py",
        "src/file://a.py",
    ],
)
@pytest.mark.parametrize("side", ["source_file", "target_file"])
def test_non_relative_paths_are_reported(side: str, path: str) -> None:
    data = dataset(edges=(edge(**{side: path}),))

    violations = EdgePathsAreRelative().check(data)

    assert len(violations) == 1
    assert violations[0].file == "arestas.csv"
    assert violations[0].key == f"o__r:{'a' * 40}:{path!r}"
    assert side.removesuffix("_file") in violations[0].message


def test_source_and_target_are_both_reported() -> None:
    data = dataset(edges=(edge(source_file="/a", target_file="../b"),))

    messages = [v.message for v in EdgePathsAreRelative().check(data)]

    assert len(messages) == 2
    assert "source" in messages[0]
    assert "target" in messages[1]


def test_all_violations_are_reported_in_deterministic_order() -> None:
    edges = (
        edge(commit_sha=sha("b"), source_file="/z"),
        edge("a/b", commit_sha=sha("c"), source_file="/y"),
        edge(commit_sha=sha("a"), source_file="/x"),
    )

    keys = [v.key for v in EdgePathsAreRelative().check(dataset(edges=edges))]

    assert keys == [f"a__b:{'c' * 40}:'/y'", f"o__r:{'a' * 40}:'/x'", f"o__r:{'b' * 40}:'/z'"]


def test_key_with_newline_keeps_render_on_one_line_per_violation() -> None:
    data = dataset(edges=(edge(source_file="a\n/b"),))
    violations = EdgePathsAreRelative().check(data)

    assert len(ValidationReport(tuple(violations)).render().splitlines()) == 1
