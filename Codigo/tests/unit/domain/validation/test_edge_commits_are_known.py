from revarq.domain.validation.edge_commits_are_known import EdgeCommitsAreKnown
from tests.fakes.contract_builders import dataset, delta, edge, release, releases, sha


def _keys(**fields: object) -> list[str]:
    return [v.key for v in EdgeCommitsAreKnown().check(dataset(**fields))]


def test_code() -> None:
    assert EdgeCommitsAreKnown.code == "edge_commits_are_known"


def test_edge_at_release_commit_is_valid() -> None:
    assert _keys(releases=releases(), edges=(edge(),)) == []


def test_edge_at_delta_commits_is_valid() -> None:
    edges = (edge(commit_sha=sha("3")), edge(commit_sha=sha("4")))

    assert _keys(releases=releases(), deltas=(delta(),), edges=edges) == []


def test_unknown_commit_is_reported_with_file_and_key() -> None:
    data = dataset(releases=releases(), edges=(edge(commit_sha=sha("9")),))

    violations = EdgeCommitsAreKnown().check(data)

    assert [(v.file, v.key) for v in violations] == [("arestas.csv", f"o__r:{'9' * 40}")]


def test_commit_known_only_to_another_repo_is_reported() -> None:
    keys = _keys(
        releases=(*releases(), release(0, "a/b", commit_char="6")),
        deltas=(delta(1, "a/b", sha_pre=sha("7")),),
        edges=(
            edge(commit_sha=sha("7")),
            edge(commit_sha=sha("6")),
            edge("a/b", commit_sha=sha("6")),
            edge("a/b", commit_sha=sha("7")),
        ),
    )

    assert keys == [f"o__r:{'6' * 40}", f"o__r:{'7' * 40}"]


def test_repeated_unknown_commit_is_reported_once_with_edge_count() -> None:
    edges = (edge(commit_sha=sha("9")), edge(commit_sha=sha("9"), source_file="src/c.py"))
    violations = EdgeCommitsAreKnown().check(dataset(releases=releases(), edges=edges))

    assert len(violations) == 1
    assert "2 edge" in violations[0].message


def test_all_unknown_commits_are_reported_in_deterministic_order() -> None:
    edges = (
        edge(commit_sha=sha("9")),
        edge("a/b", commit_sha=sha("8")),
        edge(commit_sha=sha("5")),
    )

    keys = _keys(edges=edges)

    assert keys == [f"a__b:{'8' * 40}", f"o__r:{'5' * 40}", f"o__r:{'9' * 40}"]
