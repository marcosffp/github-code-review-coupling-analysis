"""Controle de qualidade da coleta em ``logs/qc_coleta_Pn.csv``, gravado de forma atômica."""

import csv
import io
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.domain.errors import ContractViolation
from revarq.domain.models.collection_qc_record import CollectionQcRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["CsvCollectionQcStore"]

_HEADER: Final = (
    "repo_id",
    "prs_no_armazenamento",
    "soma_das_buscas",
    "sobreposicoes_nas_bordas",
    "buscas_no_teto_de_1000",
    "prs_truncados",
    "prs_anomalos",
    "ok",
)
_UNKNOWN: Final = "NA"


def _cells(record: CollectionQcRecord) -> list[str]:
    return [
        record.repo_id.value,
        str(record.stored_prs),
        _UNKNOWN if record.search_sum is None else str(record.search_sum),
        str(record.edge_overlaps),
        str(record.searches_at_cap),
        str(record.truncated_prs),
        str(record.anomalous_prs),
        "1" if record.ok else "0",
    ]


def _record(row: Mapping[str, str]) -> CollectionQcRecord:
    """A coluna ``ok`` é derivada: não é lida de volta."""
    try:
        raw_sum = row["soma_das_buscas"]
        return CollectionQcRecord(
            RepoId.parse(row["repo_id"]),
            int(row["prs_no_armazenamento"]),
            None if raw_sum == _UNKNOWN else int(raw_sum),
            int(row["sobreposicoes_nas_bordas"]),
            int(row["buscas_no_teto_de_1000"]),
            int(row["prs_truncados"]),
            int(row["prs_anomalos"]),
        )
    except (KeyError, ValueError, ContractViolation) as error:
        raise ContractViolation(
            f"invalid collection QC row for {row.get('repo_id')!r}: {error}"
        ) from error


class CsvCollectionQcStore:
    """Uma linha por repositório; ``save`` relê, troca a linha e regrava o arquivo inteiro.

    O arquivo tem uma linha por titular, então reescrever tudo é barato. Uma trava serializa
    o ler-trocar-gravar entre as threads das unidades.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._writer = AtomicFileWriter()

    def save(self, record: CollectionQcRecord) -> None:
        with self._lock:
            by_repo = {existing.repo_id.value: existing for existing in self._read()}
            by_repo[record.repo_id.value] = record
            ordered = [by_repo[name] for name in sorted(by_repo)]
            self._writer.write_text(self._path, _render(ordered))

    def read_all(self) -> list[CollectionQcRecord]:
        with self._lock:
            return self._read()

    def _read(self) -> list[CollectionQcRecord]:
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        reader = csv.DictReader(io.StringIO(text, newline=""))
        if tuple(reader.fieldnames or ()) != _HEADER:
            raise ContractViolation(
                f"{self._path}: unexpected header {reader.fieldnames!r}, expected {list(_HEADER)}"
            )
        return [_record(row) for row in reader]


def _render(records: list[CollectionQcRecord]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(_HEADER)
    writer.writerows(_cells(record) for record in records)
    return buffer.getvalue()
