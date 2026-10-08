from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from tests.fakes.diff_local_builders import diff_local_row, failed_diff_local_row


def test_header_name_folder_and_key() -> None:
    assert DIFF_LOCAL_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "linguagem",
        "janela_fixa",
        "faixa_tamanho",
        "metodo_de_merge",
        "status",
        "motivo",
        "arestas_locais",
        "arestas_completas",
        "so_local",
        "so_completa",
        "concordancia",
        "churn_local",
        "churn_completo",
        "aresta_fora_do_diff",
        "arquivos_diff",
        "arquivos_pr",
        "lista_confere",
    )
    assert DIFF_LOCAL_SCHEMA.key == ("repo_id", "pr_id")
    assert (DIFF_LOCAL_SCHEMA.name, DIFF_LOCAL_SCHEMA.folder) == ("diff_local", "validacao")


def test_both_shapes_round_trip_through_the_cells() -> None:
    for record in (
        diff_local_row(),
        diff_local_row(local_edges=3, full_edges=3, only_local=1, only_full=1, agreement=0.5),
        failed_diff_local_row(),
    ):
        assert DIFF_LOCAL_SCHEMA.decode(DIFF_LOCAL_SCHEMA.encode(record)) == record


def test_the_cells_use_the_contract_vocabulary() -> None:
    cells = DIFF_LOCAL_SCHEMA.encode(diff_local_row())
    failed = DIFF_LOCAL_SCHEMA.encode(failed_diff_local_row())

    assert (cells["linguagem"], cells["faixa_tamanho"], cells["metodo_de_merge"]) == (
        "python",
        "pequeno",
        "squash",
    )
    assert cells["status"] == "ok"
    assert failed["status"] == "falha"
    assert failed["concordancia"] == ""
