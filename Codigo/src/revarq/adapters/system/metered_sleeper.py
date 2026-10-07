"""Sleeper que informa o tempo pedido e delega a espera."""

from collections.abc import Callable

from revarq.ports.clock import Sleeper

__all__ = ["MeteredSleeper"]


class MeteredSleeper:
    def __init__(self, inner: Sleeper, on_sleep: Callable[[float], None]) -> None:
        self._inner = inner
        self._on_sleep = on_sleep

    def sleep(self, seconds: float) -> None:
        self._on_sleep(seconds)
        self._inner.sleep(seconds)
