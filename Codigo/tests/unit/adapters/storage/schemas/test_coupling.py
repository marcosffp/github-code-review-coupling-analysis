from revarq.adapters.storage.schemas.coupling import COUPLING_SCHEMA
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_header_matches_data_contract() -> None:
    assert COUPLING_SCHEMA.header == (
        "repo_id",
        "release_idx",
        "commit_sha",
        "modulo",
        "ca",
        "ce",
        "i",
        "extrator",
    )
    assert COUPLING_SCHEMA.key == ("repo_id", "release_idx", "modulo")
    assert (COUPLING_SCHEMA.name, COUPLING_SCHEMA.folder) == ("acoplamento", "dados")


def test_module_outside_asi_has_empty_instability() -> None:
    record = CouplingRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(0),
        commit_sha=Sha("a" * 40),
        module="isolated",
        afferent=0,
        efferent=0,
        instability=None,
        extractor="grimp 3.5",
    )

    row = COUPLING_SCHEMA.encode(record)

    assert row["i"] == ""
    assert COUPLING_SCHEMA.decode(row) == record


def test_instability_is_encoded_with_four_decimals() -> None:
    record = CouplingRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(1),
        commit_sha=Sha("a" * 40),
        module="core",
        afferent=1,
        efferent=3,
        instability=0.75,
        extractor="grimp 3.5",
    )

    row = COUPLING_SCHEMA.encode(record)

    assert row["i"] == "0.7500"
    assert COUPLING_SCHEMA.decode(row) == record
