import csv
import io

from revarq.application.diff_local_report import HEADER, render_diff_local_summary
from revarq.domain.models.language import Language
from revarq.domain.rules.merge_method import MergeMethod
from tests.fakes.diff_local_builders import diff_local_row, failed_diff_local_row


def _rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def test_the_header_is_the_documented_one() -> None:
    assert HEADER == (
        "escopo",
        "nome",
        "prs_sorteados",
        "prs_medidos",
        "prs_com_falha",
        "concordancia_media",
        "concordancia_minima",
        "prs_com_aresta_fora_do_diff",
        "arestas_fora_do_diff",
        "lista_confere",
        "concordancia_da_lista",
        "merge_merge",
        "merge_squash",
        "merge_rebase",
        "merge_unknown",
    )
    assert render_diff_local_summary([]).splitlines() == [",".join(HEADER)]


def test_a_language_row_and_the_repository_rows_follow_in_a_stable_order() -> None:
    rows = [
        diff_local_row(2, "o/web", language=Language.TYPESCRIPT),
        diff_local_row(
            1,
            local_edges=3,
            full_edges=3,
            only_local=1,
            only_full=1,
            agreement=0.5,
            outside_diff_edges=2,
            merge_method=MergeMethod.MERGE,
        ),
        failed_diff_local_row(3),
        diff_local_row(4, file_list_matches=False),
    ]

    result = _rows(render_diff_local_summary(rows))

    assert [(row["escopo"], row["nome"]) for row in result] == [
        ("linguagem", "python"),
        ("linguagem", "typescript"),
        ("repositorio", "o__r"),
        ("repositorio", "o__web"),
    ]
    python = result[0]
    assert python["prs_sorteados"] == "3"
    assert python["prs_medidos"] == "2"
    assert python["prs_com_falha"] == "1"
    assert python["concordancia_media"] == "0.7500"
    assert python["concordancia_minima"] == "0.5000"
    assert python["prs_com_aresta_fora_do_diff"] == "1"
    assert python["arestas_fora_do_diff"] == "2"
    assert python["lista_confere"] == "NA"
    assert (python["merge_merge"], python["merge_squash"]) == ("1", "2")
    repository = result[2]
    assert (repository["prs_medidos"], repository["lista_confere"]) == ("2", "1")
    assert repository["concordancia_da_lista"] == "0.5000"
    assert repository["concordancia_media"] == "NA"


def test_nothing_measured_is_written_as_na() -> None:
    [language, repository] = _rows(render_diff_local_summary([failed_diff_local_row(1)]))

    assert language["concordancia_media"] == "NA"
    assert language["concordancia_minima"] == "NA"
    assert repository["concordancia_da_lista"] == "NA"
