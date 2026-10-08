"""Registra os metadados de cada execução de etapa (protocolo 7.11)."""

from collections.abc import Mapping

from revarq.application.unit_of_work import RunSummary
from revarq.domain.models.run_metadata import FailedUnit, HttpActivity, RunMetadata, StageRun
from revarq.ports.clock import Clock
from revarq.ports.run_metadata_store import RunEnvironmentProbe, RunMetadataStore

__all__ = ["RunMetadataRecorder"]


class RunMetadataRecorder:
    """Junta o ambiente, a semente, o relógio e o resultado da etapa e grava no armazém.

    ``token_env`` é o nome da variável de ambiente dos tokens; o valor nunca passa por aqui.
    """

    def __init__(
        self,
        store: RunMetadataStore,
        clock: Clock,
        probe: RunEnvironmentProbe,
        *,
        seed: int,
        token_env: str,
    ) -> None:
        self._store = store
        self._clock = clock
        self._probe = probe
        self._seed = seed
        self._token_env = token_env

    def record(
        self,
        stage: str,
        summary: RunSummary,
        reasons: Mapping[str, str],
        http: HttpActivity | None,
    ) -> None:
        failed = tuple(FailedUnit(unit, reasons.get(unit)) for unit in summary.failed)
        run = StageRun(stage, self._clock.now(), http, failed)
        self._store.record(RunMetadata(self._probe.probe(), self._seed, self._token_env, run))
