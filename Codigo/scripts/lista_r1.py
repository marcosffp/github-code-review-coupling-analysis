#!/usr/bin/env python3
"""Instala e confere a lista oficial da R1 (documento v1.3, 5.2), igual para todos os integrantes.

uso: lista_r1.py install <pasta-de-dados>   copia a lista do repositório para a pasta de dados
     lista_r1.py check   <pasta-de-dados>   confere que a lista da pasta é a oficial

A lista fica em Artefatos/lista_r1/. O arquivo é conferido por `sha256` (SHA256SUMS) e, depois que
o programa a abre (o SQLite muda o arquivo), pelo `sha256` do conteúdo (CONTEUDO_SHA256): as linhas
`repo_id,linguagem` em ordem. Sai com 2 se a lista não confere; nunca sobrescreve uma lista
diferente.
"""

import hashlib
import shutil
import sqlite3
import sys
from pathlib import Path

LIST_DATE = "2026-10-24"
ARGUMENT_COUNT = 3  # programa, comando e pasta de dados
OFFICIAL = Path(__file__).resolve().parents[2] / "Artefatos" / "lista_r1"
SOURCE = OFFICIAL / f"lista_r1_{LIST_DATE}.sqlite"


def _fail(message: str) -> None:
    print(f"lista_r1: {message}", file=sys.stderr)
    raise SystemExit(2)


def _first_word(path: Path) -> str:
    return path.read_text().split()[0]


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def content_sha256(path: Path) -> str:
    """Hash das linhas ``repo_id,linguagem`` em ordem; não muda se o SQLite reescreve o arquivo."""
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "select repo_id, linguagem from candidatos_lista order by repo_id"
        )
        digest = hashlib.sha256()
        for repo_id, language in rows:
            digest.update(f"{repo_id},{language}\n".encode())
        return digest.hexdigest()
    finally:
        connection.close()


def _official() -> tuple[str, str]:
    if not SOURCE.is_file():
        _fail(f"official list not found: {SOURCE}")
    expected_file = _first_word(OFFICIAL / "SHA256SUMS")
    if _file_sha256(SOURCE) != expected_file:
        _fail("the list in Artefatos/lista_r1 does not match SHA256SUMS (corrupted or edited)")
    expected_content = _first_word(OFFICIAL / "CONTEUDO_SHA256")
    if content_sha256(SOURCE) != expected_content:
        _fail("the content of the list in Artefatos/lista_r1 does not match CONTEUDO_SHA256")
    return expected_file, expected_content


def install(data_dir: Path) -> None:
    _, content = _official()
    target = data_dir / f"revarq_{LIST_DATE}.sqlite"
    data_dir.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if content_sha256(target) != content:
            _fail(f"{target} already exists and is NOT the official list; not overwritten")
        print(f"lista_r1: {target} is already the official list")
        return
    shutil.copyfile(SOURCE, target)
    print(f"lista_r1: installed the official list in {target}")


def check(data_dir: Path) -> None:
    _, content = _official()
    target = data_dir / f"revarq_{LIST_DATE}.sqlite"
    if not target.is_file():
        _fail(f"{target} not found; run: scripts/lista_r1.py install {data_dir}")
    if content_sha256(target) != content:
        _fail(f"{target} is NOT the official list (content differs)")
    print(f"lista_r1: {target} is the official list ({content[:12]})")


def main(argv: list[str]) -> None:
    if len(argv) != ARGUMENT_COUNT or argv[1] not in {"install", "check"}:
        _fail("usage: lista_r1.py install|check <data-dir>")
    {"install": install, "check": check}[argv[1]](Path(argv[2]))


if __name__ == "__main__":
    main(sys.argv)
