"""Leitor de arquivos CSV de acréscimo (journal): a última linha de cada chave vale."""

import csv
import io
from dataclasses import dataclass

from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader

__all__ = ["CsvJournalReader", "JournalScan"]

_NEWLINE = "\n"


@dataclass(frozen=True, slots=True)
class JournalScan[R]:
    """Resultado de uma leitura do journal.

    ``needs_compaction`` é verdadeiro quando o arquivo tem linhas repetidas para a mesma
    chave ou um final incompleto (queda no meio de uma gravação).
    """

    records: list[R]
    needs_compaction: bool


class CsvJournalReader[R](CsvRecordReader[R]):
    """Lê o arquivo inteiro, ignora uma última linha incompleta e deduplica pela chave.

    Uma linha incompleta só pode ser a última (a gravação acrescenta linhas terminadas em
    ``\\n``); uma linha estragada no meio do arquivo continua sendo ``ContractViolation``.
    """

    def read_all(self) -> list[R]:
        return self.scan().records

    def scan(self) -> JournalScan[R]:
        rows, torn = self._rows_and_tail()
        latest = {self._schema.key_of(row): row for row in rows}
        records = [self._schema.decode(row) for row in latest.values()]
        return JournalScan(records, torn or len(latest) != len(rows))

    def _rows_and_tail(self) -> tuple[list[dict[str, str]], bool]:
        text = self._read_text()
        torn = bool(text) and not text.endswith(_NEWLINE)
        if torn:
            text = text[: text.rfind(_NEWLINE) + 1]
        lines = list(csv.reader(io.StringIO(text, newline="")))
        # Aspas desbalanceadas: o corte caiu dentro de uma célula entre aspas (com quebra de
        # linha), e a última linha lida é só o começo da linha incompleta.
        open_quote = torn and text.count('"') % 2 == 1
        rows = self._rows_of(lines, drop_last_if_invalid=torn, drop_last=open_quote)
        return rows, torn

    def _rows_of(
        self, lines: list[list[str]], *, drop_last_if_invalid: bool, drop_last: bool
    ) -> list[dict[str, str]]:
        if not lines:
            return []
        header, *body = lines
        self._require_expected_header(header)
        if body and (drop_last or self._invalid_tail(body, drop_last_if_invalid)):
            body = body[:-1]
        return [self._to_row(number, cells) for number, cells in enumerate(body, start=2)]

    def _invalid_tail(self, body: list[list[str]], torn: bool) -> bool:
        return torn and len(body[-1]) != len(self._schema.header)

    def _read_text(self) -> str:
        try:
            with self._path.open(encoding="utf-8-sig", newline="") as handle:
                return handle.read()
        except FileNotFoundError:
            return ""
