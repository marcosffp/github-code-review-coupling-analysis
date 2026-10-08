from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from tests.fakes.module_window_builders import module_window_row


def test_header_name_folder_and_key() -> None:
    assert MODULE_WINDOWS_SCHEMA.header == (
        "repo_id",
        "modulo",
        "janela",
        "n_arquivos",
        "janela_anterior",
        "b",
        "b_anterior",
        "crescimento_relativo",
        "crescimento_absoluto",
        "crescimento_por_30_dias",
        "n_prs_que_tocaram",
        "n_prs_total_da_janela",
        "n_prs_ok_da_janela",
    )
    assert MODULE_WINDOWS_SCHEMA.key == ("repo_id", "modulo", "janela")
    assert (MODULE_WINDOWS_SCHEMA.name, MODULE_WINDOWS_SCHEMA.folder) == ("modulo_janela", "dados")


def test_rows_with_and_without_a_previous_window_round_trip() -> None:
    first = module_window_row(
        previous_window=None,
        previous_boundary=None,
        relative_growth=None,
        absolute_growth=None,
        growth_per_30_days=None,
    )
    shrinking = module_window_row(
        boundary=1, absolute_growth=-1, relative_growth=-0.5, growth_per_30_days=-0.5
    )
    for record in (module_window_row(), first, shrinking):
        assert MODULE_WINDOWS_SCHEMA.decode(MODULE_WINDOWS_SCHEMA.encode(record)) == record


def test_undefined_values_are_written_as_empty_cells() -> None:
    cells = MODULE_WINDOWS_SCHEMA.encode(
        module_window_row(previous_boundary=0, absolute_growth=3, relative_growth=None)
    )

    assert cells["crescimento_relativo"] == ""
    assert cells["b_anterior"] == "0"
    assert cells["crescimento_absoluto"] == "3"
