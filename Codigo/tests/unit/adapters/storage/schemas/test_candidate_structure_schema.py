from revarq.adapters.storage.schemas.candidate_structure import CANDIDATE_STRUCTURE_SCHEMA
from revarq.domain.models.candidate_structure_record import CandidateStructureRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId


def test_measured_row_round_trip() -> None:
    record = CandidateStructureRecord(
        RepoId("o", "r"), Language.PYTHON, True, "ok", 10, 0.3, 0.25, 0.9, 0.95, None, 12.5, 1.0
    )

    row = CANDIDATE_STRUCTURE_SCHEMA.encode(record)

    assert row["pct_maior_modulo"] == "0.3000"
    assert row["razao_nao_resolvidos"] == ""
    assert CANDIDATE_STRUCTURE_SCHEMA.decode(row) == record


def test_failure_row_round_trip() -> None:
    record = CandidateStructureRecord(
        RepoId("o", "r"), Language.TYPESCRIPT, False, "extraction failed: x", *(None,) * 8
    )

    assert CANDIDATE_STRUCTURE_SCHEMA.decode(CANDIDATE_STRUCTURE_SCHEMA.encode(record)) == record
