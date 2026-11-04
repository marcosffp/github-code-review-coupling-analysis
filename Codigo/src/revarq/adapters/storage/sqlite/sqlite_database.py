"""Um arquivo ``.sqlite``: uma conexão, uma trava e o controle de versão do esquema."""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from revarq.domain.errors import ContractViolation

__all__ = ["STORAGE_VERSION", "SqliteDatabase"]

STORAGE_VERSION: Final = 1
_BUSY_TIMEOUT_SECONDS: Final = 30.0
_TABLES_META: Final = "revarq_tabelas"


class SqliteDatabase:
    """Uma única conexão por arquivo, protegida por uma trava (``threading.Lock``).

    Por que uma conexão com trava e não uma conexão por operação: o checkpoint grava uma linha
    por unidade, milhares de vezes, e abrir o arquivo a cada gravação custaria mais que a
    gravação. A trava serializa as transações do arquivo (o SQLite também só admite um
    escritor); leitores de outros processos continuam livres, pelo modo WAL, e ``timeout``
    espera um escritor de outro processo. A trava é interna e nunca é mantida enquanto se pede
    outra trava do adapter, então não pode formar impasse com os decoradores ``Synchronized*``,
    que são adquiridos antes dela. Predicados rodam sob a trava e não podem chamar o adapter.

    O arquivo só é criado na primeira gravação; ler um arquivo inexistente dá ``exists() ==
    False`` e o leitor devolve lista vazia.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._connection: sqlite3.Connection | None = None
        self._ready_tables: set[str] = set()

    @property
    def path(self) -> Path:
        return self._path

    def exists(self) -> bool:
        return self._path.exists()

    @contextmanager
    def writing(self) -> Iterator[sqlite3.Connection]:
        """Transação de escrita (``BEGIN IMMEDIATE``), desfeita se houver exceção."""
        with self._lock:
            yield from self._transaction(self._connect(), "BEGIN IMMEDIATE")

    @contextmanager
    def reading(self) -> Iterator[sqlite3.Connection | None]:
        """Transação de leitura; ``None`` (sem criar o arquivo) se o arquivo não existe."""
        with self._lock:
            if self._connection is None and not self._path.exists():
                yield None
                return
            yield from self._transaction(self._connect(), "BEGIN")

    def _transaction(
        self, connection: sqlite3.Connection, begin: str
    ) -> Iterator[sqlite3.Connection]:
        connection.execute(begin)
        try:
            yield connection
            connection.execute("COMMIT")
        except BaseException:
            self._ready_tables.clear()
            self._rollback(connection)
            raise

    def _rollback(self, connection: sqlite3.Connection) -> None:
        """Desfaz a transação sem mascarar o erro original; sem rollback, descarta a conexão."""
        try:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
        except sqlite3.Error:
            connection.close()
            self._connection = None

    def ensure_table(
        self,
        connection: sqlite3.Connection,
        name: str,
        signature: str,
        ddl: tuple[str, ...],
        rekey: tuple[str, ...] = (),
    ) -> None:
        """Cria a tabela (``ddl``) e grava a assinatura, ou confere a assinatura gravada.

        Se a assinatura difere mas as colunas e os tipos gravados são exatamente os de
        ``ddl[0]``, só a chave mudou: ``rekey`` refaz o índice único e a assinatura é atualizada
        (uma chave maior que a antiga não pode violar a unicidade). Outra diferença é recusada.
        """
        if name in self._ready_tables:
            return
        connection.execute(
            f'CREATE TABLE IF NOT EXISTS "{_TABLES_META}" '
            "(nome TEXT PRIMARY KEY, assinatura TEXT NOT NULL)"
        )
        row = connection.execute(
            f'SELECT assinatura FROM "{_TABLES_META}" WHERE nome = ?', (name,)
        ).fetchone()
        if row is None:
            for statement in ddl:
                connection.execute(statement)
            connection.execute(f'INSERT INTO "{_TABLES_META}" VALUES (?, ?)', (name, signature))
        elif row[0] != signature and rekey and self._same_columns(connection, name, ddl[0]):
            for statement in rekey:
                connection.execute(statement)
            connection.execute(
                f'UPDATE "{_TABLES_META}" SET assinatura = ? WHERE nome = ?', (signature, name)
            )
        elif row[0] != signature:
            raise ContractViolation(
                f"{self._path.name}: table {name!r} was created with a different schema "
                "(columns, types or key changed); migrate or remove the file"
            )
        self._ready_tables.add(name)

    @staticmethod
    def _same_columns(connection: sqlite3.Connection, name: str, create_sql: str) -> bool:
        row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
        ).fetchone()
        return row is not None and row[0] == create_sql

    def has_table(self, connection: sqlite3.Connection, name: str) -> bool:
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
        ).fetchone()
        return row is not None

    def close(self) -> None:
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None
                self._ready_tables.clear()

    def _connect(self) -> sqlite3.Connection:
        if self._connection is not None:
            return self._connection
        self._path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(
            self._path,
            timeout=_BUSY_TIMEOUT_SECONDS,
            isolation_level=None,
            check_same_thread=False,
        )
        try:
            self._configure(connection)
        except BaseException:
            connection.close()
            raise
        self._connection = connection
        return connection

    def _configure(self, connection: sqlite3.Connection) -> None:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA foreign_keys=ON")
        self._check_version(connection)

    def _check_version(self, connection: sqlite3.Connection) -> None:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            connection.execute(f"PRAGMA user_version={STORAGE_VERSION}")
        elif version != STORAGE_VERSION:
            raise ContractViolation(
                f"{self._path.name}: storage version {version}, this program uses "
                f"version {STORAGE_VERSION}"
            )
