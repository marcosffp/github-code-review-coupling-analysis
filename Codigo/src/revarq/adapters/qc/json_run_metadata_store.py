"""Metadados de execução em ``logs/metadados_Pn.json``, gravados de forma atômica."""

import json
import threading
from pathlib import Path
from typing import Final

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.domain.errors import ContractViolation
from revarq.domain.models.run_metadata import HttpActivity, RunMetadata, StageRun
from revarq.domain.models.timestamps import to_utc_iso

__all__ = ["JsonRunMetadataStore"]

_STAGES: Final = "etapas"


def _http_fields(http: HttpActivity | None) -> dict[str, object]:
    if http is None:
        return {
            "requisicoes": None,
            "requisicoes_na_rede": None,
            "acertos_de_cache": None,
            "esperas_por_retry": None,
            "esperas_por_rate_limit": None,
            "segundos_de_espera_por_rate_limit": None,
        }
    return {
        "requisicoes": http.requests,
        "requisicoes_na_rede": http.network_requests,
        "acertos_de_cache": http.requests - http.network_requests,
        "esperas_por_retry": http.retry_waits,
        "esperas_por_rate_limit": http.rate_limit_waits,
        "segundos_de_espera_por_rate_limit": http.rate_limit_wait_seconds,
    }


def _stage_entry(run: StageRun) -> dict[str, object]:
    return {
        "executada_em": to_utc_iso(run.executed_at),
        **_http_fields(run.http),
        "unidades_com_falha": [
            {"unidade": failed.unit, "motivo": failed.reason} for failed in run.failed_units
        ],
    }


class JsonRunMetadataStore:
    """Um arquivo por integrante: os campos da execução e uma entrada por etapa.

    Só entram o nome da variável do token e contagens; o valor do token nunca chega aqui. A
    ordem das chaves é fixa e as etapas saem em ordem alfabética, então a mesma entrada gera
    os mesmos bytes.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._writer = AtomicFileWriter()

    def record(self, metadata: RunMetadata) -> None:
        run = metadata.stage_run
        with self._lock:
            stages = self._stages()
            stages[run.stage] = _stage_entry(run)
            document = {
                "data_da_coleta": to_utc_iso(run.executed_at),
                "codigo_hash": metadata.environment.code_hash,
                "ferramentas": dict(metadata.environment.tools),
                "semente": metadata.seed,
                "variavel_do_token": metadata.token_env,
                _STAGES: dict(sorted(stages.items())),
            }
            text = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
            self._writer.write_text(self._path, text)

    def _stages(self) -> dict[str, object]:
        try:
            text = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        try:
            loaded = json.loads(text)
            stages = loaded[_STAGES]
        except (ValueError, KeyError, TypeError) as error:
            raise ContractViolation(f"{self._path}: unreadable run metadata") from error
        if not isinstance(stages, dict):
            raise ContractViolation(f"{self._path}: unreadable run metadata")
        return stages
