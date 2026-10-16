"""Executor idempotente de unidades de trabalho, com checkpoint por unidade."""

import logging
import threading
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from time import perf_counter

from revarq.application.lane_scheduler import LaneScheduler
from revarq.application.skip_policy import SkipPolicy
from revarq.domain.errors import ContractViolation, PermanentError, TransientError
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


@dataclass(slots=True)
class _GroupOutcome:
    """Resultado de um grupo: sucesso (True) ou falha isolada (False) por unidade, e o
    erro inesperado que interrompeu o grupo, com a unidade em que ocorreu."""

    results: dict[str, bool] = field(default_factory=dict)
    error: tuple[str, BaseException] | None = None


class UnitOfWorkRunner:
    """Executa unidades de trabalho com checkpoint por unidade.

    ``work`` deve ser idempotente por unidade, substituindo seus registros por
    chave (por exemplo com ``replace_matching``), pois gravar os registros e o
    checkpoint não é uma operação atômica. Uma falha no próprio checkpoint
    (``progress.mark``) aborta a etapa de propósito (fail-fast). Unidades que
    falharam são tentadas novamente na próxima execução.

    Com ``max_workers == 1`` as unidades rodam em série, na ordem de entrada. Com
    mais workers, grupos diferentes (``group_of``) rodam em paralelo, e as unidades
    de um mesmo grupo seguem em série, dentro de um único worker. Nesse caso
    ``progress`` e ``logger`` precisam ser seguros para threads (o executor não
    trava nada por conta própria) e ``work`` não pode dividir estado mutável entre
    grupos diferentes. O resumo sai sempre na ordem de entrada.
    """

    def __init__(  # noqa: PLR0913 - o coordenador de pistas é opcional
        self,
        stage: str,
        progress: ProgressStore,
        skip_policy: SkipPolicy,
        logger: RunLogger,
        *,
        max_workers: int = 1,
        lanes: LaneScheduler | None = None,
    ) -> None:
        if max_workers < 1:
            raise ContractViolation(f"max_workers must be >= 1, got {max_workers}")
        self._stage = stage
        self._progress = progress
        self._skip_policy = skip_policy
        self._logger = logger
        self._max_workers = max_workers
        self._lanes = lanes

    def run(
        self,
        units: Iterable[str],
        work: Callable[[str], None],
        *,
        group_of: Callable[[str], str] | None = None,
    ) -> RunSummary:
        ordered = tuple(dict.fromkeys(units))
        if self._lanes is not None:
            return self._run_on_lanes(ordered, work, self._lanes)
        if self._max_workers == 1:
            return self._run_serial(ordered, work)
        return self._run_parallel(ordered, work, group_of)

    def _run_on_lanes(
        self, ordered: tuple[str, ...], work: Callable[[str], None], lanes: LaneScheduler
    ) -> RunSummary:
        """Uma thread dedicada por token: o coordenador entrega cada unidade a um só trabalhador."""
        skipped = {unit for unit in ordered if self._skip_policy.should_skip(self._stage, unit)}
        pending = [unit for unit in ordered if unit not in skipped]
        results = lanes.run(pending, lambda unit: self._execute(unit, work))
        return RunSummary(
            completed=tuple(unit for unit in ordered if results.get(unit) is True),
            skipped=tuple(unit for unit in ordered if unit in skipped),
            failed=tuple(unit for unit in ordered if results.get(unit) is False),
        )

    def _run_serial(self, ordered: tuple[str, ...], work: Callable[[str], None]) -> RunSummary:
        completed: list[str] = []
        skipped: list[str] = []
        failed: list[str] = []
        for unit in ordered:
            if self._skip_policy.should_skip(self._stage, unit):
                skipped.append(unit)
            elif self._execute(unit, work):
                completed.append(unit)
            else:
                failed.append(unit)
        return RunSummary(tuple(completed), tuple(skipped), tuple(failed))

    def _run_parallel(
        self,
        ordered: tuple[str, ...],
        work: Callable[[str], None],
        group_of: Callable[[str], str] | None,
    ) -> RunSummary:
        skipped = {unit for unit in ordered if self._skip_policy.should_skip(self._stage, unit)}
        pending = [unit for unit in ordered if unit not in skipped]
        outcomes = self._run_groups(_group_units(pending, group_of), work)
        _raise_first_error(ordered, outcomes)
        results = {unit: ok for outcome in outcomes for unit, ok in outcome.results.items()}
        return RunSummary(
            completed=tuple(unit for unit in ordered if results.get(unit) is True),
            skipped=tuple(unit for unit in ordered if unit in skipped),
            failed=tuple(unit for unit in ordered if results.get(unit) is False),
        )

    def _run_groups(
        self, groups: list[list[str]], work: Callable[[str], None]
    ) -> list[_GroupOutcome]:
        aborted = threading.Event()
        pool = ThreadPoolExecutor(
            max_workers=min(self._max_workers, max(1, len(groups))),
            thread_name_prefix=f"revarq-{self._stage}",
        )
        try:
            futures = [pool.submit(self._run_group, group, work, aborted) for group in groups]
            return [future.result() for future in futures]
        except BaseException:
            aborted.set()  # por exemplo, Ctrl+C na thread principal: nada novo começa
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)

    def _run_group(
        self, group: list[str], work: Callable[[str], None], aborted: threading.Event
    ) -> _GroupOutcome:
        outcome = _GroupOutcome()
        for unit in group:
            if aborted.is_set():
                break
            try:
                outcome.results[unit] = self._execute(unit, work)
            except BaseException as error:  # repassada ao chamador depois que tudo parar
                aborted.set()
                _TECHNICAL_LOG.error(
                    "%s:%s: unexpected %s, aborting the stage",
                    self._stage,
                    unit,
                    type(error).__name__,
                )
                outcome.error = (unit, error)
                break
        return outcome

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


def _group_units(units: list[str], group_of: Callable[[str], str] | None) -> list[list[str]]:
    """Agrupa as unidades pela chave de grupo, na ordem do primeiro aparecimento."""
    groups: dict[str, list[str]] = {}
    for unit in units:
        key = unit if group_of is None else group_of(unit)
        groups.setdefault(key, []).append(unit)
    return list(groups.values())


def _raise_first_error(ordered: tuple[str, ...], outcomes: list[_GroupOutcome]) -> None:
    """Relança o erro inesperado da unidade que aparece primeiro na entrada, se houver."""
    errors = {outcome.error[0]: outcome.error[1] for outcome in outcomes if outcome.error}
    for unit in ordered:
        if unit in errors:
            raise errors[unit]
