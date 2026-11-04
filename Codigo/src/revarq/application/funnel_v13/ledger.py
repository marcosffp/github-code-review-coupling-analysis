"""Livro da evidência bruta (decisão 4): o que foi observado, gravado antes de qualquer decisão.

A evidência não leva ``versao_criterio``. Reavaliar com limiares novos reusa estas linhas sem
chamar a rede. Uma observação nova com outro ``request_hash`` é acrescentada; a mesma
observação (mesma chave) é idempotente.
"""

import hashlib
import threading
from collections.abc import Callable, Iterable
from datetime import datetime

from revarq.application.funnel_v13 import evidence_codec as codec
from revarq.application.funnel_v13.evidence import (
    STUDY_END,
    STUDY_START,
    CandidateEvidence,
    PullRequestHarvest,
    StructuralMeasures,
)
from revarq.application.funnel_v13.writes import put
from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.records import RawEvidenceRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.run_stamp import UNKNOWN_STAMP, RunStamp
from revarq.domain.rules.staleness import is_stale
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = [
    "TIME_BOUND_RESOURCES",
    "EvidenceLedger",
    "RecordingEvidence",
    "recorded_metadata",
    "recorded_structures",
    "request_hash",
]

_WINDOW = f"{STUDY_START.date()}..{STUDY_END.date()}"  # [início, corte)
TIME_BOUND_RESOURCES = frozenset({"merged_pr_count", "pull_request_harvest", "structure"})
"""O que cobre a janela do estudo: visto antes do corte, vence quando o corte passa (a coleta pode
começar antes do corte e ser completada depois)."""


def request_hash(resource: str, scope: str) -> str:
    """Identifica a requisição lógica; o corpo da resposta fica no payload, não aqui."""
    return hashlib.sha256(f"{resource}|{scope}".encode()).hexdigest()[:16]


class EvidenceLedger:
    """Lê tudo uma vez e atende as consultas da memória; seguro para várias threads."""

    def __init__(
        self, reader: RecordReader[RawEvidenceRecord], writer: RecordWriter[RawEvidenceRecord]
    ) -> None:
        self._writer = writer
        self._lock = threading.Lock()
        self._rows: dict[tuple[RepoId, str, str, str, str], RawEvidenceRecord] = {
            _key(row): row for row in reader.read_all()
        }

    def find(self, repo: RepoId, resource: str, scope: str) -> RawEvidenceRecord | None:
        key = (repo, resource, scope, request_hash(resource, scope), codec.FORMAT)
        with self._lock:
            return self._rows.get(key)

    def record(self, row: RawEvidenceRecord) -> None:
        if row.format != codec.FORMAT:
            raise ContractViolation(f"unsupported raw evidence format: {row.format!r}")
        key = _key(row)
        put(self._writer, [row], lambda item: _key(item) == key)
        with self._lock:
            self._rows[key] = row


def recorded_structures(rows: Iterable[RawEvidenceRecord]) -> dict[RepoId, StructuralMeasures]:
    """A medição estrutural gravada de cada repositório (a mais recente, se houver repetida).

    É o que as métricas v1.3 leem para o crescimento ``g_{k+1}`` da RQ4, sem refazer extração.
    """
    scope = STUDY_END.date().isoformat()
    latest: dict[RepoId, RawEvidenceRecord] = {}
    for row in rows:
        if row.resource != "structure" or row.scope != scope or row.format != codec.FORMAT:
            continue
        kept = latest.get(row.repo_id)
        if kept is None or row.observed_at > kept.observed_at:
            latest[row.repo_id] = row
    return {repo: codec.decode_structure(row.payload) for repo, row in latest.items()}


def recorded_metadata(rows: Iterable[RawEvidenceRecord]) -> dict[RepoId, RepositoryMetadata]:
    """Os metadados gravados de cada repositório (o mais recente): idade e presença de CI da RQ1."""
    latest: dict[RepoId, RawEvidenceRecord] = {}
    for row in rows:
        if row.resource != "repository_metadata" or row.format != codec.FORMAT:
            continue
        kept = latest.get(row.repo_id)
        if kept is None or row.observed_at > kept.observed_at:
            latest[row.repo_id] = row
    return {repo: codec.decode_metadata(row.payload) for repo, row in latest.items()}


def _key(row: RawEvidenceRecord) -> tuple[RepoId, str, str, str, str]:
    return (row.repo_id, row.resource, row.scope, row.request_hash, row.format)


class RecordingEvidence:
    """Decorador de ``CandidateEvidence``: consulta o livro antes da rede e grava o que observou.

    Falha técnica nunca é gravada: só entra no livro o que foi de fato medido. Uma medição de
    estrutura que falhou (``failure``), ou cujos 14 snapshots falharam (``pair_failure``), também
    não entra, para a retentativa medir de novo.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - cada colaborador é uma dependência distinta
        self,
        inner: CandidateEvidence,
        repo: RepoId,
        ledger: EvidenceLedger,
        now: Callable[[], datetime],
        stamp: RunStamp = UNKNOWN_STAMP,
        bots_digest: str = "sem-lista",
    ) -> None:
        self._bots_digest = bots_digest
        self._stamp = stamp
        self._inner = inner
        self._repo = repo
        self._ledger = ledger
        self._now = now

    def metadata(self) -> RepositoryMetadata:
        return self._through(
            "repository_metadata",
            "current",
            self._inner.metadata,
            codec.encode_metadata,
            codec.decode_metadata,
        )

    def merged_pr_count(self) -> int:
        return self._through(
            "merged_pr_count",
            _WINDOW,
            self._inner.merged_pr_count,
            codec.encode_merged_count,
            codec.decode_merged_count,
        )

    def harvest(self) -> PullRequestHarvest:
        return self._through(
            "pull_request_harvest",
            f"{_WINDOW}|bots={self._bots_digest[:12]}",
            self._inner.harvest,
            codec.encode_harvest,
            codec.decode_harvest,
        )

    def structure(self) -> StructuralMeasures:
        return self._through(
            "structure",
            STUDY_END.date().isoformat(),
            self._inner.structure,
            codec.encode_structure,
            codec.decode_structure,
            storable=lambda value: value.failure is None and value.pair_failure is None,
        )

    def _stale(self, resource: str, saved: RawEvidenceRecord) -> bool:
        horizon = STUDY_END if resource in TIME_BOUND_RESOURCES else None
        return is_stale(horizon, saved.observed_at, self._now())

    def _through[T](  # noqa: PLR0913, PLR0917 - um par codificar/decodificar por recurso
        self,
        resource: str,
        scope: str,
        fetch: Callable[[], T],
        encode: Callable[[T], str],
        decode: Callable[[str], T],
        storable: Callable[[T], bool] = lambda _value: True,
    ) -> T:
        saved = self._ledger.find(self._repo, resource, scope)
        if saved is not None and not self._stale(resource, saved):
            return decode(saved.payload)
        value = fetch()
        if storable(value):
            self._ledger.record(
                RawEvidenceRecord(
                    self._repo,
                    resource,
                    scope,
                    request_hash(resource, scope),
                    codec.FORMAT,
                    self._now(),
                    encode(value),
                    **self._stamp.fields(),
                )
            )
        return value
