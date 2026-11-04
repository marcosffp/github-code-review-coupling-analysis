import hashlib
import importlib.util
import sqlite3
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "lista_r1.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("lista_r1", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _list(path: Path, rows: list[tuple[str, str]]) -> None:
    connection = sqlite3.connect(path)
    connection.execute(
        "create table candidatos_lista (repo_id text not null, linguagem text not null)"
    )
    connection.executemany("insert into candidatos_lista values (?, ?)", rows)
    connection.commit()
    connection.close()


@pytest.fixture
def official(tmp_path: Path) -> tuple[ModuleType, Path]:
    module = _load()
    folder = tmp_path / "lista_r1"
    folder.mkdir()
    source = folder / f"lista_r1_{module.LIST_DATE}.sqlite"
    _list(source, [("b__two", "python"), ("a__one", "typescript")])
    (folder / "SHA256SUMS").write_text(f"{hashlib.sha256(source.read_bytes()).hexdigest()}  x\n")
    (folder / "CONTEUDO_SHA256").write_text(module.content_sha256(source) + "\n")
    setattr(module, "OFFICIAL", folder)  # noqa: B010 - o script guarda os caminhos em constantes
    setattr(module, "SOURCE", source)  # noqa: B010
    return module, tmp_path / "dados"


def test_install_copies_the_official_list_and_check_accepts_it(
    official: tuple[ModuleType, Path],
) -> None:
    module, data = official

    module.install(data)
    module.check(data)

    assert (data / f"revarq_{module.LIST_DATE}.sqlite").is_file()


def test_the_content_hash_ignores_row_order_and_file_layout(tmp_path: Path) -> None:
    module = _load()
    first, second = tmp_path / "1.sqlite", tmp_path / "2.sqlite"
    _list(first, [("a__one", "python"), ("b__two", "python")])
    _list(second, [("b__two", "python"), ("a__one", "python")])

    assert module.content_sha256(first) == module.content_sha256(second)


def test_install_never_overwrites_a_different_list(official: tuple[ModuleType, Path]) -> None:
    module, data = official
    data.mkdir()
    target = data / f"revarq_{module.LIST_DATE}.sqlite"
    _list(target, [("x__y", "python")])

    with pytest.raises(SystemExit) as error:
        module.install(data)

    assert error.value.code == 2
    assert (
        module.content_sha256(target)
        != (Path(module.OFFICIAL) / "CONTEUDO_SHA256").read_text().strip()
    )


def test_check_refuses_a_missing_or_different_list(official: tuple[ModuleType, Path]) -> None:
    module, data = official
    with pytest.raises(SystemExit) as missing:
        module.check(data)
    module.install(data)
    connection = sqlite3.connect(data / f"revarq_{module.LIST_DATE}.sqlite")
    connection.execute("insert into candidatos_lista values ('c__three', 'python')")
    connection.commit()
    connection.close()
    with pytest.raises(SystemExit) as different:
        module.check(data)

    assert (missing.value.code, different.value.code) == (2, 2)


def test_an_edited_official_file_is_refused(official: tuple[ModuleType, Path]) -> None:
    module, data = official
    connection = sqlite3.connect(module.SOURCE)
    connection.execute("insert into candidatos_lista values ('z__z', 'python')")
    connection.commit()
    connection.close()

    with pytest.raises(SystemExit) as error:
        module.install(data)

    assert error.value.code == 2
