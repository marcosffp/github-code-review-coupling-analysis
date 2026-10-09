from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from tests.fakes.sar_builders import module_window_sar_row


def test_header_name_folder_and_key() -> None:
    assert MODULE_WINDOW_SAR_SCHEMA.header == (
        "repo_id",
        "modulo",
        "janela",
        "linguagem",
        "n_prs",
        "sar_medio",
        "sar_encolhido",
        "b",
        "b_anterior",
        "crescimento_relativo",
        "crescimento_absoluto",
        "crescimento_por_30_dias",
    )
    assert MODULE_WINDOW_SAR_SCHEMA.key == ("repo_id", "modulo", "janela")
    assert MODULE_WINDOW_SAR_SCHEMA.name == "metricas_modulo_janela"


def test_rows_round_trip_with_the_empty_cells() -> None:
    bare = module_window_sar_row(
        "x",
        1,
        prs_count=0,
        mean_sar=None,
        shrunk_sar=None,
        previous_boundary=None,
        relative_growth=None,
        absolute_growth=None,
        growth_per_30_days=None,
    )
    for record in (module_window_sar_row(), bare):
        decoded = MODULE_WINDOW_SAR_SCHEMA.decode(MODULE_WINDOW_SAR_SCHEMA.encode(record))
        assert decoded == record
    assert MODULE_WINDOW_SAR_SCHEMA.encode(bare)["sar_encolhido"] == ""
