from revarq.adapters.storage.schemas.deltas import DELTAS_SCHEMA
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def test_header_matches_data_contract() -> None:
    assert DELTAS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "sha_pre",
        "sha_pos",
        "asi_pre",
        "asi_pos",
        "delta_i",
        "delta_relativo",
        "status_calculo",
    )
    assert DELTAS_SCHEMA.key == ("repo_id", "pr_id")
    assert (DELTAS_SCHEMA.name, DELTAS_SCHEMA.folder) == ("delta_pr", "dados")


def test_round_trip() -> None:
    record = DeltaRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=42,
        sha_pre=Sha("a" * 40),
        sha_pos=Sha("b" * 40),
        status=CalculationStatus.OK,
        asi_pre=0.5,
        asi_pos=0.625,
        delta_i=0.125,
        delta_relative=0.0625,
    )

    row = DELTAS_SCHEMA.encode(record)

    assert row["delta_relativo"] == "0.0625"
    assert DELTAS_SCHEMA.decode(row) == record


def test_failed_calculation_has_empty_values() -> None:
    record = DeltaRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=43,
        sha_pre=Sha("a" * 40),
        sha_pos=Sha("b" * 40),
        status=CalculationStatus.FAILURE,
        asi_pre=None,
        asi_pos=None,
        delta_i=None,
        delta_relative=None,
    )

    row = DELTAS_SCHEMA.encode(record)

    assert [row[c] for c in ("asi_pre", "asi_pos", "delta_i", "delta_relativo")] == ["", "", "", ""]
    assert DELTAS_SCHEMA.decode(row) == record
