from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _edge(source: str, target: str) -> EdgeRecord:
    return EdgeRecord(
        repo_id=RepoId("psf", "requests"),
        commit_sha=Sha("a" * 40),
        source_file=source,
        target_file=target,
        extractor="grimp 3.5",
    )


def test_equal_edges_are_deduplicated_in_sets() -> None:
    edges = {_edge("a.py", "b.py"), _edge("a.py", "b.py"), _edge("b.py", "a.py")}

    assert len(edges) == 2
