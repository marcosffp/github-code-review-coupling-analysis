"""Checkpoint persistido através das portas de storage."""

from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.clock import Clock
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["RecordProgressStore"]

type _Key = tuple[str, str]


class RecordProgressStore:
    """Checkpoint com custo constante por consulta e por marca.

    O arquivo é lido uma vez, na primeira consulta, para um índice em memória em que a
    última linha de cada ``(etapa, unidade)`` vale. ``mark`` grava uma única linha: por
    ``append`` quando o escritor o oferece (journal), senão por ``upsert`` (chave natural),
    senão por ``replace_matching``. Não tem trava própria: quem divide o checkpoint entre
    threads o envolve em ``SynchronizedProgressStore`` (uma trava só).
    """

    def __init__(
        self,
        reader: RecordReader[ProgressRecord],
        writer: RecordWriter[ProgressRecord],
        clock: Clock,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._clock = clock
        self._index: dict[_Key, ProgressRecord] | None = None

    def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
        record = self._loaded().get((stage, unit))
        return None if record is None else record.status

    def mark(
        self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
    ) -> None:
        index = self._loaded()
        entry = ProgressRecord(stage, unit, status, self._clock.now(), reason)
        self._persist(entry)
        index[(stage, unit)] = entry

    def close(self) -> None:
        """Compacta o arquivo (ordenado, sem linhas repetidas), se o escritor souber fazê-lo."""
        compact = getattr(self._writer, "compact", None)
        if compact is not None:
            compact()

    def _loaded(self) -> dict[_Key, ProgressRecord]:
        if self._index is None:
            self._index = {
                (record.stage, record.unit): record for record in self._reader.read_all()
            }
        return self._index

    def _persist(self, entry: ProgressRecord) -> None:
        append = getattr(self._writer, "append", None)
        upsert = getattr(self._writer, "upsert", None)
        if append is not None:
            append([entry])
        elif upsert is not None:
            upsert([entry])
        else:
            self._writer.replace_matching(lambda record: _is_unit(record, entry), [entry])


def _is_unit(record: ProgressRecord, entry: ProgressRecord) -> bool:
    return record.stage == entry.stage and record.unit == entry.unit
