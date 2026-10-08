"""Java saiu do estudo (L15, D1): a configuração, os dados e a busca o recusam."""

import sqlite3
from pathlib import Path

import pytest

from revarq.cli.collect_prs import main as collect_prs
from revarq.domain.models.language import Language
from tests.e2e.census_run import CensusRun

_ADAPTERS = ("csv", "sqlite")


def test_java_is_not_a_language_of_the_study() -> None:
    assert {language.value for language in Language} == {"typescript", "python"}
    with pytest.raises(ValueError, match="java"):
        Language("java")


@pytest.mark.parametrize(
    ("section", "line"),
    [
        ("[github.manifest_files]", 'java = ["pom.xml"]'),
        ("[extractors]", 'java_executable = "java"'),
    ],
)
def test_a_java_key_in_the_config_exits_with_two_and_names_the_protocol(
    section: str, line: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = CensusRun(tmp_path / "run", "csv")
    text = run.config_file.read_text(encoding="utf-8")
    run.config_file.write_text(text.replace(section, f"{section}\n{line}", 1), encoding="utf-8")

    assert run.command(collect_prs) == 2

    error = capsys.readouterr().err
    assert "Java is out of the study" in error
    assert "L15/D1" in error


@pytest.mark.parametrize("adapter", _ADAPTERS)
def test_stored_data_with_java_is_refused_with_a_clear_message(
    adapter: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = CensusRun(tmp_path / adapter, adapter)
    _turn_the_roster_into_java(run)

    code = run.command(collect_prs)

    captured = capsys.readouterr()
    assert code != 0
    assert "Java is no longer supported" in captured.out + captured.err


def _turn_the_roster_into_java(run: CensusRun) -> None:
    if run.adapter == "csv":
        path = run.data_dir / "dados" / f"repos_{run.member.value}.csv"
        text = path.read_text(encoding="utf-8").replace(",python,", ",java,")
        path.write_text(text, encoding="utf-8")
        return
    database = run.data_dir / f"revarq_{run.member.value}.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE repos SET linguagem = 'java'")
    connection.close()
