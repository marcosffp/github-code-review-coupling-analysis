"""Executor idempotente de unidades de trabalho, com checkpoint por unidade."""

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from time import perf_counter

from revarq.application.skip_policy import SkipPolicy
from revarq.domain.errors import PermanentError, TransientError
from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger

__all__ = ["RunSummary", "UnitOfWorkRunner"]

_TECHNICAL_LOG = logging.getLogger("revarq.unit_of_work")


@dataclass(frozen=True, slots=True)
class RunSummary:
    completed: tuple[str, ...]
    skipped: tuple[str, ...]
    failed: tuple[str, ...]

    @property
    def has_failures(self) -> bool:
        return bool(self.failed)


class UnitOfWorkRunner:
    """Executa unidades de trabalho com checkpoint por unidade.

    ``work`` deve ser idempotente por unidade, substituindo seus registros por
    chave (por exemplo com ``replace_matching``), pois gravar os registros e o
    checkpoint não é uma operação atômica. Uma falha no próprio checkpoint
    (``progress.mark``) aborta a etapa de propósito (fail-fast). Unidades que
    falharam são tentadas novamente na próxima execução.
    """

    def __init__(
        self,
        stage: str,
        progress: ProgressStore,
        skip_policy: SkipPolicy,
        logger: RunLogger,
    ) -> None:
        self._stage = stage
        self._progress = progress
        self._skip_policy = skip_policy
        self._logger = logger

    def run(self, units: Iterable[str], work: Callable[[str], None]) -> RunSummary:
        completed: list[str] = []
        skipped: list[str] = []
        failed: list[str] = []
        for unit in dict.fromkeys(units):
            if self._skip_policy.should_skip(self._stage, unit):
                skipped.append(unit)
            elif self._execute(unit, work):
                completed.append(unit)
            else:
                failed.append(unit)
        return RunSummary(tuple(completed), tuple(skipped), tuple(failed))

    def _execute(self, unit: str, work: Callable[[str], None]) -> bool:
        started = perf_counter()
        try:
            work(unit)
        except (TransientError, PermanentError) as error:
            self._record_failure(unit, str(error))
            self._timing(unit, "failed", perf_counter() - started)
            _TECHNICAL_LOG.info(
                "%s:%s: failed after %.3fs", self._stage, unit, perf_counter() - started
            )
            return False
        self._progress.mark(self._stage, unit, ProgressStatus.OK)
        self._timing(unit, "completed", perf_counter() - started)
        _TECHNICAL_LOG.info(
            "%s:%s: completed in %.3fs", self._stage, unit, perf_counter() - started
        )
        return True

    def _timing(self, unit: str, status: str, seconds: float) -> None:
        timing = getattr(self._logger, "timing", None)
        if callable(timing):
            timing(self._stage, unit, status, seconds)

    def _record_failure(self, unit: str, reason: str) -> None:
        self._logger.failure(unit, reason)
        self._progress.mark(self._stage, unit, ProgressStatus.FAILURE, reason)
