from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from tests.fakes.contract_builders import snapshot_row


def test_header_matches_data_contract() -> None:
    assert SNAPSHOTS_SCHEMA.header == (
        "repo_id",
        "janela",
        "data_fim",
        "sha",
        "data_commit",
        "motivo",
    )
    assert SNAPSHOTS_SCHEMA.key == ("repo_id", "janela")
    assert (SNAPSHOTS_SCHEMA.name, SNAPSHOTS_SCHEMA.folder) == ("snapshots", "dados")


def test_round_trip_with_a_commit() -> None:
    record = snapshot_row(3, "psf/requests", "c")

    row = SNAPSHOTS_SCHEMA.encode(record)

    assert row["janela"] == "3"
    assert row["sha"] == "c" * 40
    assert row["motivo"] == ""
    assert SNAPSHOTS_SCHEMA.decode(row) == record


def test_round_trip_without_a_commit_leaves_sha_and_date_empty() -> None:
    record = snapshot_row(1, char=None)

    row = SNAPSHOTS_SCHEMA.encode(record)

    assert (row["sha"], row["data_commit"], row["motivo"]) == ("", "", "no commit yet")
    assert SNAPSHOTS_SCHEMA.decode(row) == record
