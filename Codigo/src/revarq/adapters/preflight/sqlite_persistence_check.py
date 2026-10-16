"""Validação da persistência do SQLite em WAL, numa tabela descartável de pasta temporária."""

import sqlite3
import tempfile
from pathlib import Path

from revarq.domain.errors import PermanentError

__all__ = ["SqlitePersistenceCheck"]

_ROWS = 50


class SqlitePersistenceCheck:
    """Escreve, lê de volta, confere o modo WAL e a integridade e simula uma queda.

    A queda é uma transação aberta cuja conexão é abandonada sem ``commit``; ao reabrir, só o que
    foi confirmado pode existir (nenhuma unidade pela metade).
    """

    def run(self) -> str:
        with tempfile.TemporaryDirectory(prefix="revarq-preflight-") as directory:
            database = Path(directory) / "check.sqlite"
            self._write_and_read(database)
            self._interrupt_and_resume(database)
        return f"{_ROWS} rows round-tripped, WAL on, integrity ok, interrupted write left no trace"

    def _write_and_read(self, database: Path) -> None:
        connection = sqlite3.connect(database)
        try:
            mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if str(mode).lower() != "wal":
                raise PermanentError(f"sqlite journal mode is {mode!r}, not WAL")
            connection.execute("CREATE TABLE unit (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
            with connection:
                connection.executemany(
                    "INSERT INTO unit VALUES (?, ?)", [(n, f"row-{n}") for n in range(_ROWS)]
                )
        finally:
            connection.close()
        reader = sqlite3.connect(database)
        try:
            rows = reader.execute("SELECT id, payload FROM unit ORDER BY id").fetchall()
            if rows != [(n, f"row-{n}") for n in range(_ROWS)]:
                raise PermanentError("rows read back differ from the rows written")
            if reader.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise PermanentError("sqlite integrity check failed")
        finally:
            reader.close()

    def _interrupt_and_resume(self, database: Path) -> None:
        crashed = sqlite3.connect(database, isolation_level=None)
        crashed.execute("BEGIN")
        crashed.execute("INSERT INTO unit VALUES (?, ?)", (_ROWS, "in flight"))
        crashed.close()  # sem COMMIT: equivale a uma queda no meio da unidade
        resumed = sqlite3.connect(database)
        try:
            count = resumed.execute("SELECT COUNT(*) FROM unit").fetchone()[0]
            if count != _ROWS:
                raise PermanentError(f"an interrupted write left {count - _ROWS} stray row(s)")
            with resumed:
                resumed.execute("INSERT INTO unit VALUES (?, ?)", (_ROWS, "resumed"))
            if resumed.execute("SELECT COUNT(*) FROM unit").fetchone()[0] != _ROWS + 1:
                raise PermanentError("resuming after the interruption did not persist the unit")
        finally:
            resumed.close()
