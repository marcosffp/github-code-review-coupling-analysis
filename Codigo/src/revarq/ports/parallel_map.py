"""Porta que aplica uma função a vários itens independentes, talvez em paralelo."""

from collections.abc import Callable, Sequence
from typing import Protocol

__all__ = ["ParallelMap", "serial_map"]


class ParallelMap(Protocol):
    def __call__[T, R](self, function: Callable[[T], R], items: Sequence[T]) -> list[R]:
        """Os resultados de ``function`` sobre ``items``, na ordem de ``items``.

        A ordem do resultado não depende de quem terminou primeiro; uma exceção da função sobe
        para quem chamou.
        """
        ...


def serial_map[T, R](function: Callable[[T], R], items: Sequence[T]) -> list[R]:
    return [function(item) for item in items]
