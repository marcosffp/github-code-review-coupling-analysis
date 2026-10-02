from revarq.domain.models.file_edge import FileEdge
from revarq.domain.rules.edge_filter import internal_production_edges
from revarq.domain.rules.python_production_files import PythonProductionFiles

_CLASSIFIER = PythonProductionFiles()


def test_keeps_internal_production_edge() -> None:
    files = ["a.py", "b.py"]

    result = internal_production_edges([FileEdge("a.py", "b.py")], files, _CLASSIFIER)

    assert result == (FileEdge("a.py", "b.py"),)


def test_drops_edge_to_untracked_external_file() -> None:
    result = internal_production_edges([FileEdge("a.py", "ext.py")], ["a.py"], _CLASSIFIER)

    assert result == ()


def test_drops_edge_from_untracked_file() -> None:
    result = internal_production_edges([FileEdge("ext.py", "a.py")], ["a.py"], _CLASSIFIER)

    assert result == ()


def test_drops_edge_with_test_on_either_end() -> None:
    files = ["a.py", "tests/test_a.py"]
    edges = [FileEdge("tests/test_a.py", "a.py"), FileEdge("a.py", "tests/test_a.py")]

    assert internal_production_edges(edges, files, _CLASSIFIER) == ()


def test_drops_self_edge() -> None:
    assert internal_production_edges([FileEdge("a.py", "a.py")], ["a.py"], _CLASSIFIER) == ()


def test_duplicates_collapse_into_one() -> None:
    edges = [FileEdge("a.py", "b.py"), FileEdge("a.py", "b.py")]

    result = internal_production_edges(edges, ["a.py", "b.py"], _CLASSIFIER)

    assert result == (FileEdge("a.py", "b.py"),)


def test_output_is_sorted() -> None:
    files = ["a.py", "b.py", "c.py"]
    edges = [FileEdge("c.py", "a.py"), FileEdge("a.py", "c.py"), FileEdge("a.py", "b.py")]

    result = internal_production_edges(edges, files, _CLASSIFIER)

    assert result == (
        FileEdge("a.py", "b.py"),
        FileEdge("a.py", "c.py"),
        FileEdge("c.py", "a.py"),
    )


def test_accepts_one_shot_iterable_of_edges() -> None:
    edges = iter([FileEdge("a.py", "b.py")])

    assert internal_production_edges(edges, {"a.py", "b.py"}, _CLASSIFIER) == (
        FileEdge("a.py", "b.py"),
    )
