"""Coordenador de pistas: uma thread dedicada por conta/token, uma fila, nenhum item em dobro."""

import threading
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final

from revarq.domain.errors import ConfigurationError, TokenUnavailable
from revarq.ports.clock import Clock, Sleeper
from revarq.ports.lane_source import LaneSource
from revarq.ports.run_logger import RunLogger

__all__ = ["LaneScheduler"]

_PARK_SLICE: Final = 30.0
"""Uma espera longa é dormida em fatias, para a parada (Ctrl+C, erro de outro trabalhador) valer."""
_IDLE_SLICE: Final = 1.0
_UNKNOWN_WAIT: Final = timedelta(seconds=60)
"""A API não disse quando a cota volta: espera um minuto em vez de insistir."""
MAX_HANDBACKS: Final = 10
"""Limites que o pedido de uma mesma unidade provocou: passado disso, ela é a causa, não a cota."""
_LONG_PARK: Final = timedelta(minutes=5)
"""Uma pista parada por mais que isto deixa uma pista de reserva assumir o trabalho."""


@dataclass(slots=True)
class _Run:
    queue: deque[str]
    in_flight: set[str] = field(default_factory=set)
    results: dict[str, bool] = field(default_factory=dict)
    error: tuple[str, BaseException] | None = None
    condition: threading.Condition = field(default_factory=threading.Condition)
    aborted: threading.Event = field(default_factory=threading.Event)
    standby: deque[str] = field(default_factory=deque)
    threads: list[threading.Thread] = field(default_factory=list)
    retired: set[str] = field(default_factory=set)
    handbacks: dict[str, int] = field(default_factory=dict)


class LaneScheduler:
    """Distribui unidades entre trabalhadores, cada um preso a uma pista (um token por conta).

    - **Dedicação.** A thread de uma pista só usa os tokens dela (``LaneSource.bind``). Se o
      token não pode atender, o cliente HTTP levanta ``TokenUnavailable`` *antes* de pedir; aqui a
      unidade volta ao início da fila e a thread dorme até a pista voltar (sem consumir CPU).
    - **Sem duplicar.** Cada unidade está na fila *ou* em execução, nunca nos dois: quem a tira da
      fila a marca em voo, sob uma trava. O progresso só é gravado quando a unidade termina; o que
      ela já tinha gravado (evidência, PRs) é idempotente, então reexecutar não repete cota nem
      linha.
    - **Substituição.** Pista sem token vivo (credencial recusada) se aposenta e a primeira pista
      de reserva assume o lugar. Sem nenhuma pista viva e com trabalho pendente, a etapa para com
      um erro de configuração claro, em vez de tentar para sempre.
    - **Concorrência.** ``threads_per_lane`` threads por pista (padrão 1: a regra estrita). Mais
      de uma só ajuda a sobrepor o trabalho local ao da API, e cada uma segue presa à sua pista;
      o gate por conta mantém uma requisição em voo.
    - **Unidade que trava as pistas.** Se o pedido de uma mesma unidade provoca um limite
      ``MAX_HANDBACKS`` vezes (a resposta traz o limite, mesmo com a cota já renovada), o problema
      é ela, não a cota: ela falha (``False``) e não gasta mais cota. Devolução por orçamento
      já conhecido (a pista nem pediu) nunca conta, então uma cota esgotada em todas as pistas
      não derruba unidade nenhuma.
    - **Cota esgotada.** Uma pista parada por mais de ``_LONG_PARK`` deixa uma pista de reserva viva
      assumir o trabalho; a parada volta a trabalhar quando a cota volta (o limite de pistas vale
      para quem começa, não para quem volta).
    """

    def __init__(  # noqa: PLR0913 - portas e parâmetros do coordenador
        self,
        lanes: LaneSource,
        clock: Clock,
        sleeper: Sleeper,
        logger: RunLogger,
        *,
        max_lanes: int | None = None,
        threads_per_lane: int = 1,
    ) -> None:
        self._lanes = lanes
        self._clock = clock
        self._sleeper = sleeper
        self._logger = logger
        self._max_lanes = max_lanes
        self._threads_per_lane = max(1, threads_per_lane)

    def run(self, units: Sequence[str], execute: Callable[[str], bool]) -> dict[str, bool]:
        """Executa ``units``; ``execute`` devolve se a unidade teve sucesso. Lê os resultados."""
        run = _Run(deque(units))
        live = list(self._lanes.lanes())
        if not live:
            raise ConfigurationError("no GitHub token is enabled for the collection")
        cap = len(live) if self._max_lanes is None else max(1, min(self._max_lanes, len(live)))
        run.standby.extend(live[cap:])
        self._logger.info(
            f"lanes: {cap} active, {len(run.standby)} standby, "
            f"{self._threads_per_lane} thread(s) each"
        )
        with run.condition:
            for lane in live[:cap]:
                self._start(run, lane, execute)
        self._join(run)
        if run.error is not None:
            raise run.error[1]
        if run.queue:
            raise ConfigurationError(
                f"{len(run.queue)} unit(s) left and no usable GitHub token: "
                "every token was rejected or disabled"
            )
        return run.results

    def _start(self, run: _Run, lane: str, execute: Callable[[str], bool]) -> None:
        for _ in range(self._threads_per_lane):
            thread = threading.Thread(
                target=self._work, args=(run, lane, execute), name="revarq-lane", daemon=True
            )
            run.threads.append(thread)
            thread.start()

    def _join(self, run: _Run) -> None:
        index = 0
        while True:
            with run.condition:
                if index >= len(run.threads):
                    return
                thread = run.threads[index]
            thread.join()
            index += 1

    def _work(self, run: _Run, lane: str, execute: Callable[[str], bool]) -> None:
        self._lanes.bind(lane)
        label = self._lanes.label(lane)
        while not run.aborted.is_set():
            if not self._lanes.alive(lane):
                self._retire(run, lane, execute)
                return
            ready = self._lanes.ready_at(lane, self._clock.now())
            if ready is not None:
                self._park(run, ready)
                continue
            unit = self._take(run)
            if unit is None:
                return
            self._run_one(run, lane, unit, execute, label)

    def _run_one(
        self, run: _Run, lane: str, unit: str, execute: Callable[[str], bool], label: str
    ) -> None:
        try:
            ok = execute(unit)
        except TokenUnavailable as unavailable:
            self._logger.info(
                f"{label}: {unit} handed back ({unavailable.reason}); "
                f"{'lane retired' if unavailable.permanent else 'lane parked'}"
            )
            if unavailable.after_request and self._is_poison(run, unit):
                self._fail_unit(run, unit)
                return
            self._give_back(run, unit)
            if not unavailable.permanent:
                until = unavailable.ready_at or self._clock.now() + _UNKNOWN_WAIT
                if until - self._clock.now() > _LONG_PARK:
                    self._promote(run, execute)
                self._park(run, until)
            return
        except BaseException as error:  # repassada ao chamador depois que tudo parar
            with run.condition:
                run.error = run.error or (unit, error)
                run.in_flight.discard(unit)
                run.aborted.set()
                run.condition.notify_all()
            return
        with run.condition:
            run.results[unit] = ok
            run.in_flight.discard(unit)
            run.condition.notify_all()
        if ok:
            self._lanes.unit_done(lane)
        self._logger.info(f"{label}: {unit} {'done' if ok else 'failed'}")

    def _is_poison(self, run: _Run, unit: str) -> bool:
        """O pedido desta unidade já provocou um limite ``MAX_HANDBACKS`` vezes."""
        with run.condition:
            count = run.handbacks.get(unit, 0) + 1
            run.handbacks[unit] = count
            return count >= MAX_HANDBACKS

    def _fail_unit(self, run: _Run, unit: str) -> None:
        self._logger.failure(
            unit, f"given up: its requests hit the rate limit {MAX_HANDBACKS} times"
        )
        with run.condition:
            run.results[unit] = False
            run.in_flight.discard(unit)
            run.condition.notify_all()

    def _promote(self, run: _Run, execute: Callable[[str], bool]) -> None:
        """Põe a primeira pista de reserva viva para trabalhar enquanto esta espera a cota."""
        with run.condition:
            while run.standby:
                substitute = run.standby.popleft()
                if self._lanes.alive(substitute):
                    self._logger.info(f"{self._lanes.label(substitute)} takes over a parked lane")
                    self._start(run, substitute, execute)
                    return

    def _take(self, run: _Run) -> str | None:
        """A próxima unidade, ou ``None`` quando não resta nada nem em voo (fim do trabalho)."""
        with run.condition:
            while not run.aborted.is_set():
                if run.queue:
                    unit = run.queue.popleft()
                    run.in_flight.add(unit)
                    return unit
                if not run.in_flight:
                    return None
                run.condition.wait(timeout=_IDLE_SLICE)  # alguém pode devolver uma unidade
        return None

    def _give_back(self, run: _Run, unit: str) -> None:
        with run.condition:
            run.in_flight.discard(unit)
            run.queue.appendleft(unit)
            run.condition.notify_all()

    def _park(self, run: _Run, until: datetime) -> None:
        """Dorme até ``until`` em fatias: nenhuma tentativa, nenhum uso de CPU."""
        while not run.aborted.is_set():
            remaining = (until - self._clock.now()).total_seconds()
            if remaining <= 0:
                return
            self._sleeper.sleep(min(remaining, _PARK_SLICE))

    def _retire(self, run: _Run, lane: str, execute: Callable[[str], bool]) -> None:
        """A pista perdeu o último token: a primeira reserva viva assume (uma vez por pista)."""
        with run.condition:
            if lane in run.retired:
                return
            run.retired.add(lane)
            while run.standby:
                substitute = run.standby.popleft()
                if self._lanes.alive(substitute):
                    self._logger.info(
                        f"{self._lanes.label(lane)} retired; "
                        f"{self._lanes.label(substitute)} takes over"
                    )
                    self._start(run, substitute, execute)
                    return
            self._logger.info(f"{self._lanes.label(lane)} retired; no standby lane left")
            run.condition.notify_all()
