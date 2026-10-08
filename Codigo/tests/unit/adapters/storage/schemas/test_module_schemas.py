from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from tests.fakes.module_builders import module_row, module_summary


def test_modules_table_header_name_and_key() -> None:
    assert MODULES_SCHEMA.header == ("repo_id", "modulo", "raiz", "n_arquivos", "regra")
    assert MODULES_SCHEMA.key == ("repo_id", "modulo")
    assert (MODULES_SCHEMA.name, MODULES_SCHEMA.folder) == ("modulos", "dados")


def test_summary_table_header_name_and_key() -> None:
    assert MODULE_SUMMARIES_SCHEMA.header == (
        "repo_id",
        "janela",
        "sha",
        "n_modulos",
        "n_arquivos_producao",
        "n_arquivos_sem_dono",
        "fracao_maior_modulo",
    )
    assert MODULE_SUMMARIES_SCHEMA.key == ("repo_id",)
    assert (MODULE_SUMMARIES_SCHEMA.name, MODULE_SUMMARIES_SCHEMA.folder) == (
        "modulos_resumo",
        "dados",
    )


def test_a_module_row_round_trips_through_the_cells() -> None:
    record = module_row("pkg.api", root="src/pkg/api", file_count=7)

    cells = MODULES_SCHEMA.encode(record)

    assert cells["regra"] == "python_core"
    assert MODULES_SCHEMA.decode(cells) == record


def test_a_summary_round_trips_through_the_cells() -> None:
    record = module_summary(largest_share=0.123456)

    cells = MODULE_SUMMARIES_SCHEMA.encode(record)

    assert cells["fracao_maior_modulo"] == "0.1235"
    assert MODULE_SUMMARIES_SCHEMA.decode(cells) == module_summary(largest_share=0.1235)


def test_a_missing_share_is_an_empty_cell() -> None:
    record = module_summary(production_files=0, module_count=0, largest_share=None)

    cells = MODULE_SUMMARIES_SCHEMA.encode(record)

    assert MODULE_SUMMARIES_SCHEMA.decode(cells) == record
