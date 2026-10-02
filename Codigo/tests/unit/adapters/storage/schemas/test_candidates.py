from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId


def test_header_matches_the_internal_file() -> None:
    assert CANDIDATES_SCHEMA.header == (
        "repo_id",
        "linguagem",
        "aceito",
        "criterio_reprovado",
        "n_releases_estaveis",
        "n_prs_merged_total",
        "pct_prs_com_revisao",
        "pct_prs_bot",
    )
    assert CANDIDATES_SCHEMA.key == ("repo_id",)
    assert (CANDIDATES_SCHEMA.name, CANDIDATES_SCHEMA.folder) == ("selecao_candidatos", "dados")


def test_accepted_candidate_round_trip() -> None:
    record = CandidateRecord(
        RepoId("psf", "requests"), Language.PYTHON, True, None, 12, 300, 0.75, 0.1
    )

    row = CANDIDATES_SCHEMA.encode(record)

    assert row["aceito"] == "1"
    assert row["criterio_reprovado"] == ""
    assert row["pct_prs_com_revisao"] == "0.7500"
    assert CANDIDATES_SCHEMA.decode(row) == record


def test_rejected_candidate_round_trip_with_missing_metrics() -> None:
    record = CandidateRecord(
        RepoId("psf", "requests"), Language.PYTHON, False, "C3", None, 100, None, None
    )

    row = CANDIDATES_SCHEMA.encode(record)

    assert row["aceito"] == "0"
    assert row["criterio_reprovado"] == "C3"
    assert row["n_releases_estaveis"] == ""
    assert CANDIDATES_SCHEMA.decode(row) == record
