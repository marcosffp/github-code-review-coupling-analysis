from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from tests.fakes.sar_builders import sar_row


def test_header_name_folder_and_key() -> None:
    assert PULL_REQUEST_SAR_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "linguagem",
        "janela_fixa",
        "dr",
        "ti",
        "ar",
        "nr",
        "n_aprovacoes",
        "n_changes_requested",
        "horas_ate_primeira_revisao",
        "n_comentarios_conversa",
        "fracao_comentarios_autor",
        "sar",
        "sar_minmax",
        "sar_winsor",
        "sar_residual",
        "linhas_alteradas",
        "arquivos_alterados",
        "n_modulos_tocados",
        "tipo_pr",
        "e_bot",
        "e_agente_ia",
        "teve_revisao_humana",
        "cria_ou_remove_modulo",
        "pr_grande",
    )
    assert PULL_REQUEST_SAR_SCHEMA.key == ("repo_id", "pr_id")
    assert PULL_REQUEST_SAR_SCHEMA.name == "metricas_pr_sar"


def test_rows_round_trip_with_and_without_the_optional_cells() -> None:
    bare = sar_row(
        2, hours_to_first_review=None, author_comment_share=None, creates_or_removes_module=None
    )
    for record in (sar_row(1), bare):
        assert PULL_REQUEST_SAR_SCHEMA.decode(PULL_REQUEST_SAR_SCHEMA.encode(record)) == record

    assert PULL_REQUEST_SAR_SCHEMA.encode(bare)["horas_ate_primeira_revisao"] == ""
