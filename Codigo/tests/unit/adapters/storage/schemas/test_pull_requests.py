from dataclasses import replace
from datetime import UTC, datetime

from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from tests.fakes.contract_builders import pull_request_detail_fields, pull_request_record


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
        "titulo",
        "rotulos",
        "autor_associacao",
        "pronto_para_revisao_em",
        "primeira_revisao_em",
        "mesclado_por",
        "pais_do_merge",
        "metodo_de_merge",
        "numero_no_assunto_do_merge",
        "base_ref",
        "adicoes",
        "delecoes",
        "arquivos_alterados_total",
        "n_commits",
        "truncado",
        "em_pilha",
        "pr_grande",
        "cria_ou_remove_modulo",
        "janela_fixa",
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
        **(
            pull_request_detail_fields()
            | {
                "title": 'fix: "a, b"\nsegunda linha \U0001f600',
                "labels": ("bug", "a;b", 'say "hi"'),
                "merge_parents": (Sha("c" * 40), Sha("d" * 40)),
                "creates_or_removes_module": True,
            }
        ),
    )

    row = PULL_REQUESTS_SCHEMA.encode(record)

    assert row["tempo_merge_h"] == "36.00"
    assert row["modulos_tocados"] == "api;core"
    assert row["amostra_delta"] == "1"
    assert row["pais_do_merge"] == f"{'c' * 40};{'d' * 40}"
    assert row["metodo_de_merge"] == "squash"
    assert row["cria_ou_remove_modulo"] == "1"
    assert PULL_REQUESTS_SCHEMA.decode(row) == record


def test_missing_optional_details_are_empty_cells() -> None:
    record = PullRequestRecord(
        **(
            pull_request_detail_fields()
            | {
                "author_association": None,
                "ready_for_review_at": None,
                "first_review_at": None,
                "merged_by": None,
                "merge_parents": (),
                "additions": None,
                "deletions": None,
                "total_changed_files": None,
                "commit_count": None,
                "merge_subject_pr_number": None,
                "creates_or_removes_module": None,
            }
            | _minimal_fields()
        )
    )

    row = PULL_REQUESTS_SCHEMA.encode(record)

    for column in (
        "autor_associacao",
        "pronto_para_revisao_em",
        "primeira_revisao_em",
        "mesclado_por",
        "pais_do_merge",
        "adicoes",
        "delecoes",
        "arquivos_alterados_total",
        "n_commits",
        "numero_no_assunto_do_merge",
        "cria_ou_remove_modulo",
        "janela_fixa",
    ):
        assert row[column] == "", column
    assert PULL_REQUESTS_SCHEMA.decode(row) == record


def _minimal_fields() -> dict[str, object]:
    return {
        "repo_id": RepoId("psf", "requests"),
        "pr_id": 1,
        "member": Member.P5,
        "window": WindowIndex(1),
        "created_at": datetime(2024, 1, 1, tzinfo=UTC),
        "merged_at": datetime(2024, 1, 2, tzinfo=UTC),
        "merge_commit_sha": Sha("a" * 40),
        "parent_sha": Sha("b" * 40),
        "author_login": "alice",
        "author_is_bot": False,
        "author_is_ai_agent": False,
        "reviewer_count": 0,
        "had_human_review": False,
        "comment_count": 0,
        "iteration_count": 0,
        "merge_time_hours": 24.0,
        "changed_files": 0,
        "production_files": 0,
        "discussed_files": 0,
        "changed_lines": 0,
        "pr_type": PullRequestType.FIX,
        "touched_modules": (),
        "touched_module_count": 0,
        "total_modules": 0,
        "in_delta_sample": False,
    }


def test_fixed_window_round_trips_as_a_plain_number() -> None:
    record = replace(pull_request_record(1), fixed_window=24)

    row = PULL_REQUESTS_SCHEMA.encode(record)

    assert row["janela_fixa"] == "24"
    assert PULL_REQUESTS_SCHEMA.decode(row) == record


def test_a_pull_request_only_in_the_fixed_grid_has_an_empty_release_window() -> None:
    record = replace(pull_request_record(1), window=None, fixed_window=3)

    row = PULL_REQUESTS_SCHEMA.encode(record)

    assert (row["janela"], row["janela_fixa"]) == ("", "3")
    assert PULL_REQUESTS_SCHEMA.decode(row) == record
