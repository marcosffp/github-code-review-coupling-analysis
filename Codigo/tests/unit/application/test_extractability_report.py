import csv
import io

from revarq.application.extractability_report import HEADER, render_extractability
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.extractability import ExtractabilityRow


def _rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def _row(
    *,
    language: Language | None = Language.TYPESCRIPT,
    measured: int = 10,
    workspace: int = 1,
    alias: int = 1,
    external: int = 50,
) -> ExtractabilityRow:
    return ExtractabilityRow(
        RepoId.from_full_name("o/r"), language, 3, measured, workspace, alias, external
    )


def test_the_header_is_the_documented_one() -> None:
    assert HEADER == (
        "repo_id",
        "linguagem",
        "snapshots",
        "arestas_medidas",
        "workspace",
        "alias",
        "externo",
        "nao_resolvidos",
        "razao",
        "limite",
        "dentro_do_limite",
    )
    assert render_extractability([], 0.3).splitlines() == [",".join(HEADER)]


def test_a_row_inside_the_limit() -> None:
    [row] = _rows(render_extractability([_row()], 0.3))

    assert row == {
        "repo_id": "o__r",
        "linguagem": "typescript",
        "snapshots": "3",
        "arestas_medidas": "10",
        "workspace": "1",
        "alias": "1",
        "externo": "50",
        "nao_resolvidos": "2",
        "razao": "0.2000",
        "limite": "0.3",
        "dentro_do_limite": "1",
    }


def test_a_row_above_the_limit_is_flagged() -> None:
    [row] = _rows(render_extractability([_row(workspace=5)], 0.3))

    assert (row["razao"], row["dentro_do_limite"]) == ("0.6000", "0")


def test_nothing_to_measure_is_not_applicable_but_inside_the_limit() -> None:
    [row] = _rows(render_extractability([_row(measured=0, workspace=0, alias=0)], 0.3))

    assert (row["razao"], row["dentro_do_limite"]) == ("NA", "1")


def test_unresolved_imports_without_edges_are_infinite_and_outside() -> None:
    [row] = _rows(render_extractability([_row(measured=0)], 0.3))

    assert (row["razao"], row["dentro_do_limite"]) == ("inf", "0")


def test_an_unknown_language_is_not_applicable() -> None:
    [row] = _rows(render_extractability([_row(language=None)], 0.3))

    assert row["linguagem"] == "NA"
