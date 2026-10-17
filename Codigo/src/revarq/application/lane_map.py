"""``ParallelMap`` sobre as pistas: cada item vira uma unidade do ``LaneScheduler``."""

from collections.abc import Callable, Sequence

from revarq.application.lane_scheduler import LaneScheduler
from revarq.domain.errors import PermanentError

__all__ = ["LaneMap"]


class LaneMap:
    """Aplica uma função aos itens com uma thread dedicada por conta (token).

    Sem coordenador (um só trabalhador, ou sem tokens reais) ou com um item só, roda em série na
    thread de quem chamou, como antes. O resultado sai na ordem dos itens, então não depende de
    qual pista terminou primeiro.
    """

    def __init__(self, scheduler: Callable[[], LaneScheduler | None]) -> None:
        self._scheduler = scheduler

    def __call__[T, R](self, function: Callable[[T], R], items: Sequence[T]) -> list[R]:
        scheduler = self._scheduler() if len(items) > 1 else None
        if scheduler is None:
            return [function(item) for item in items]
        results: dict[int, R] = {}

        def execute(unit: str) -> bool:
            index = int(unit)
            results[index] = function(items[index])
            return True

        outcome = scheduler.run([str(index) for index in range(len(items))], execute)
        abandoned = sorted(int(unit) for unit, ok in outcome.items() if not ok)
        if abandoned:
            raise PermanentError(
                f"{len(abandoned)} parallel request(s) were given up after hitting the rate limit"
            )
        return [results[index] for index in range(len(items))]
