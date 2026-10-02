from revarq.adapters.storage.schemas.edges import EDGES_SCHEMA
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_header_matches_data_contract() -> None:
    assert EDGES_SCHEMA.header == (
        "repo_id",
        "commit_sha",
        "arquivo_origem",
        "arquivo_destino",
        "extrator",
    )
    assert EDGES_SCHEMA.key == ("repo_id", "commit_sha", "arquivo_origem", "arquivo_destino")
    assert (EDGES_SCHEMA.name, EDGES_SCHEMA.folder) == ("arestas", "dados")


def test_round_trip() -> None:
    record = EdgeRecord(
        repo_id=RepoId("psf", "requests"),
        commit_sha=Sha("a" * 40),
        source_file="src/requests/api.py",
        target_file="src/requests/sessions.py",
        extractor="grimp 3.5",
    )

    assert EDGES_SCHEMA.decode(EDGES_SCHEMA.encode(record)) == record
