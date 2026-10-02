"""Divisão de um intervalo de busca para ficar abaixo do teto de resultados."""

from collections.abc import Callable, Iterator
from datetime import datetime, timedelta

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.timestamps import require_aware

__all__ = ["search_intervals"]

type Interval = tuple[datetime, datetime]
type CountFunction = Callable[[datetime, datetime], int]

_MIN_SPLITTABLE_SECONDS = 2


def search_intervals(
    count: CountFunction, start: datetime, end: datetime, cap: int = 1000
) -> tuple[Interval, ...]:
    """Divide ``[start, end]`` ao meio enquanto ``count`` passar de ``cap``.

    Os intervalos saem em ordem e contíguos (o fim de um é o início do próximo).
    O qualificador ``merged:`` é inclusivo nas duas pontas, então o filtro exato
    ``(start, end]`` fica para quem consome.
    """
    require_aware(start, "start")
    require_aware(end, "end")
    if start > end:
        raise ContractViolation("search interval start must not be after end")
    if cap < 1:
        raise ContractViolation("search cap must be at least 1")
    return tuple(_split(count, start, end, cap))


def _split(count: CountFunction, start: datetime, end: datetime, cap: int) -> Iterator[Interval]:
    if count(start, end) <= cap:
        yield (start, end)
        return
    middle = _middle(start, end)
    yield from _split(count, start, middle, cap)
    yield from _split(count, middle, end, cap)


def _middle(start: datetime, end: datetime) -> datetime:
    seconds = int((end - start).total_seconds())
    if seconds < _MIN_SPLITTABLE_SECONDS:
        raise PermanentError(
            f"search interval {start.isoformat()}..{end.isoformat()} "
            "exceeds the result cap and cannot be split further"
        )
    return start + timedelta(seconds=seconds // 2)
