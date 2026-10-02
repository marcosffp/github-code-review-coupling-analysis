"""Executor idempotente de unidades de trabalho, com checkpoint por unidade."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from revarq.application.skip_policy import SkipPolicy
from revarq.domain.errors import PermanentError, TransientError
from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger

__all__ = ["RunSummary", "UnitOfWorkRunner"]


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
        try:
            work(unit)
        except (TransientError, PermanentError) as error:
            self._record_failure(unit, str(error))
            return False
        self._progress.mark(self._stage, unit, ProgressStatus.OK)
        return True

    def _record_failure(self, unit: str, reason: str) -> None:
        self._logger.failure(unit, reason)
        self._progress.mark(self._stage, unit, ProgressStatus.FAILURE, reason)
