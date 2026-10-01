from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus


def test_header_matches_data_contract() -> None:
    assert REPOS_SCHEMA.header == (
        "repo_id",
        "integrante",
        "linguagem",
        "n_releases_estaveis",
        "n_prs_merged_total",
        "pct_prs_com_revisao",
        "pct_prs_bot",
        "n_modulos",
        "status",
        "criterio_reprovado",
    )
    assert REPOS_SCHEMA.key == ("repo_id",)
    assert (REPOS_SCHEMA.name, REPOS_SCHEMA.folder) == ("repos", "dados")


def test_rejected_repository_round_trip() -> None:
    record = RepositoryRecord(
        repo_id=RepoId("psf", "requests"),
        member=Member.P5,
        language=Language.PYTHON,
        status=RepositoryStatus.REJECTED,
        stable_release_count=12,
        failed_criteria=("C7", "C9"),
    )

    row = REPOS_SCHEMA.encode(record)

    assert row["pct_prs_bot"] == ""
    assert row["criterio_reprovado"] == "C7;C9"
    assert REPOS_SCHEMA.decode(row) == record


def test_ratios_are_encoded_with_four_decimals() -> None:
    record = RepositoryRecord(
        repo_id=RepoId("psf", "requests"),
        member=Member.P5,
        language=Language.PYTHON,
        status=RepositoryStatus.STARTER,
        stable_release_count=12,
        merged_pr_total=300,
        reviewed_pr_ratio=0.75,
        bot_pr_ratio=0.1,
        module_count=7,
    )

    row = REPOS_SCHEMA.encode(record)

    assert row["pct_prs_com_revisao"] == "0.7500"
    assert REPOS_SCHEMA.decode(row) == record
