"""Logger que também conta, por thread, cada falha registrada (descarte de entidade)."""

from collections.abc import Callable

from revarq.ports.run_logger import RunLogger

__all__ = ["ActivityRunLogger"]


class ActivityRunLogger:
    """Repassa ao logger de verdade e avisa o contador da thread a cada ``failure``.

    As fontes do GitHub registram com ``failure`` cada PR anômalo que descartam; contar aqui
    dá o descarte de um candidato sem mudar as fontes.
    """

    def __init__(self, inner: RunLogger, on_failure: Callable[[], None]) -> None:
        self._inner = inner
        self._on_failure = on_failure

    def info(self, message: str) -> None:
        self._inner.info(message)

    def failure(self, unit: str, reason: str) -> None:
        self._on_failure()
        self._inner.failure(unit, reason)

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)  # ``timing`` e demais extensões opcionais do logger
