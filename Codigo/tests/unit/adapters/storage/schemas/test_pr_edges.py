from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from tests.fakes.pr_edge_builders import (
    failed_pr_edge_row,
    pr_edge_row,
    pr_edge_rows_without_production,
)


def test_header_name_folder_and_key() -> None:
    assert PR_EDGES_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "status",
        "motivo",
        "churn_total",
        "churn_entre",
        "churn_intra",
        "delta_fronteira",
        "churn_total_por_arquivo",
        "churn_entre_por_arquivo",
        "churn_intra_por_arquivo",
        "delta_fronteira_por_arquivo",
        "n_arquivos_producao",
        "modulos_tocados",
        "cria_ou_remove_modulo",
        "pr_grande",
        "nao_resolvidos",
        "tempo_ms",
    )
    assert PR_EDGES_SCHEMA.key == ("repo_id", "pr_id")
    assert (PR_EDGES_SCHEMA.name, PR_EDGES_SCHEMA.folder) == ("pr_arestas", "dados")


def test_the_three_shapes_round_trip_through_the_cells() -> None:
    for record in (
        pr_edge_row(boundary_delta=-1, boundary_delta_per_file=-0.5, touched_modules=("a", "b")),
        failed_pr_edge_row(),
        pr_edge_rows_without_production(),
    ):
        assert PR_EDGES_SCHEMA.decode(PR_EDGES_SCHEMA.encode(record)) == record


def test_status_and_empty_cells_are_written_as_the_contract_says() -> None:
    cells = PR_EDGES_SCHEMA.encode(failed_pr_edge_row())

    assert cells["status"] == "falha"
    assert cells["churn_total"] == ""
    assert PR_EDGES_SCHEMA.encode(pr_edge_rows_without_production())["status"] == (
        "sem_arquivos_de_producao"
    )
