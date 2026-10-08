from datetime import UTC, datetime

from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex


def test_header_matches_data_contract() -> None:
    assert PULL_REQUESTS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "integrante",
        "janela",
        "created_at",
        "merged_at",
        "merge_commit_sha",
        "parent_sha",
        "autor_login",
        "autor_e_bot",
        "autor_e_agente_ia",
        "n_revisores",
        "teve_revisao_humana",
        "n_comentarios",
        "n_iteracoes",
        "tempo_merge_h",
        "arquivos_alterados",
        "n_arquivos_producao",
        "arquivos_discutidos",
        "linhas_alteradas",
        "tipo_pr",
        "modulos_tocados",
        "n_modulos_tocados",
        "total_modulos",
        "amostra_delta",
    )
    assert PULL_REQUESTS_SCHEMA.key == ("repo_id", "pr_id")
    assert (PULL_REQUESTS_SCHEMA.name, PULL_REQUESTS_SCHEMA.folder) == ("pr_dados", "dados")


def test_round_trip() -> None:
    record = PullRequestRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=42,
        member=Member.P5,
        window=WindowIndex(2),
        created_at=datetime(2024, 1, 1, tzinfo=UTC),
        merged_at=datetime(2024, 1, 2, 12, tzinfo=UTC),
        merge_commit_sha=Sha("a" * 40),
        parent_sha=Sha("b" * 40),
        author_login="dev-ana",
        author_is_bot=False,
        author_is_ai_agent=True,
        reviewer_count=2,
        had_human_review=True,
        comment_count=5,
        iteration_count=1,
        merge_time_hours=36.0,
        changed_files=4,
        production_files=3,
        discussed_files=2,
        changed_lines=120,
        pr_type=PullRequestType.FIX,
        touched_modules=("api", "core"),
        touched_module_count=2,
        total_modules=7,
        in_delta_sample=True,
    )

    row = PULL_REQUESTS_SCHEMA.encode(record)

    assert row["tempo_merge_h"] == "36.00"
    assert row["modulos_tocados"] == "api;core"
    assert row["amostra_delta"] == "1"
    assert PULL_REQUESTS_SCHEMA.decode(row) == record
