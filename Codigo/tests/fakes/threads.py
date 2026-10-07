"""Auxiliar de testes de concorrência: threads que largam juntas, sem `sleep`."""

import threading
from collections.abc import Callable

__all__ = ["JOIN_TIMEOUT", "run_in_threads"]

JOIN_TIMEOUT = 30.0
_START_TIMEOUT = 5.0


def run_in_threads(count: int, target: Callable[[int], object]) -> None:
    """Roda ``target(índice)`` em ``count`` threads que começam juntas.

    Os tempos limite só existem para transformar um deadlock em falha. A primeira
    exceção levantada por uma thread (na ordem dos índices) é relançada.
    """
    barrier = threading.Barrier(count, timeout=_START_TIMEOUT)
    errors: dict[int, BaseException] = {}

    def _body(index: int) -> None:
        try:
            barrier.wait()
            target(index)
        except BaseException as error:  # repassada ao teste
            errors[index] = error

    threads = [threading.Thread(target=_body, args=(index,), daemon=True) for index in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=JOIN_TIMEOUT)
        if thread.is_alive():
            raise AssertionError("a thread did not finish: possible deadlock")
    if errors:
        raise errors[min(errors)]
