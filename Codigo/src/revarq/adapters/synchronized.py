"""Decoradores que serializam, com uma trava, o acesso de várias threads a portas.

Cada decorador tem a sua própria trava (não reentrante) e só expõe os métodos da
porta. Métodos opcionais, procurados pelos chamadores com ``getattr(objeto, nome,
None)``, só existem no decorador quando existem no objeto decorado.

Regras de uso:

- Deve haver exatamente UM decorador por objeto decorado. Dois decoradores sobre o
  mesmo objeto têm duas travas, não se excluem, e atualizações de ler-modificar-gravar
  podem se perder. Todas as threads devem receber o mesmo decorador.
- Predicados e demais callbacks rodam sob a trava, então não podem chamar o mesmo
  decorador (a trava não é reentrante e isso trava a thread para sempre).
- Iteráveis recebidos (``records``) são materializados ANTES de pegar a trava, para
  que um gerador preguiçoso, que talvez use o decorador, não prenda a trava.
"""

import threading
from collections.abc import Callable, Iterable
from functools import wraps
from typing import Final

from revarq.domain.models.progress_status import ProgressStatus
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = [
    "SynchronizedProgressStore",
    "SynchronizedRecordReader",
    "SynchronizedRecordWriter",
    "SynchronizedRunLogger",
]

_MANY: Final = "replace_matching_many"
_RECORDS_ONLY: Final = frozenset({"append", "upsert"})
_LOGGER_OPTIONAL: Final = frozenset({"timing"})


def _locked[**P, T](lock: threading.Lock, function: Callable[P, T]) -> Callable[P, T]:
    """Devolve ``function`` executada sempre com ``lock`` adquirida."""

    @wraps(function)
    def call(*args: P.args, **kwargs: P.kwargs) -> T:
        with lock:
            return function(*args, **kwargs)

    return call


def _optional_method(
    inner: object, lock: threading.Lock, name: str, allowed: frozenset[str]
) -> Callable[..., None]:
    """Método opcional de ``inner`` sob a trava, ou ``AttributeError`` se ele não existir."""
    method = getattr(inner, name, None) if name in allowed else None
    if method is None:
        raise AttributeError(name)
    return _locked(lock, method)


class SynchronizedRecordWriter[R]:
    """Escritor de registros com uma trava em todas as gravações.

    Use um único decorador por escritor (veja o módulo). ``replace_matching_many``,
    ``append`` e ``upsert`` só existem se o escritor decorado os tiver. O predicado roda sob a
    trava e não pode chamar este decorador.
    """

    def __init__(self, inner: RecordWriter[R]) -> None:
        self._inner = inner
        self._lock = threading.Lock()

    def replace_matching(self, predicate: Callable[[R], bool], records: Iterable[R]) -> None:
        materialized = list(records)
        with self._lock:
            self._inner.replace_matching(predicate, materialized)

    def overwrite(self, records: Iterable[R]) -> None:
        materialized = list(records)
        with self._lock:
            self._inner.overwrite(materialized)

    def __getattr__(self, name: str) -> Callable[..., None]:
        # `_inner` e `_lock` são gravados no __init__; antes disso, nada é opcional.
        if name == _MANY:
            return self._optional(name, self._locked_many)
        if name in _RECORDS_ONLY:
            return self._optional(name, self._locked_records)
        raise AttributeError(name)

    def _optional(
        self, name: str, wrap: Callable[[Callable[..., None]], Callable[..., None]]
    ) -> Callable[..., None]:
        method = getattr(self._inner, name, None)
        if method is None:
            raise AttributeError(name)
        return wrap(method)

    def _locked_many(self, method: Callable[..., None]) -> Callable[..., None]:
        def replace_matching_many(predicate: Callable[[R], bool], records: Iterable[R]) -> None:
            materialized = list(records)
            with self._lock:
                method(predicate, materialized)

        return replace_matching_many

    def _locked_records(self, method: Callable[..., None]) -> Callable[..., None]:
        def write(records: Iterable[R]) -> None:
            materialized = list(records)
            with self._lock:
                method(materialized)

        return write


class SynchronizedRecordReader[R]:
    """Leitor de registros com uma trava em ``read_all``.

    Use um único decorador por leitor (veja o módulo).
    """

    def __init__(self, inner: RecordReader[R]) -> None:
        self._inner = inner
        self._lock = threading.Lock()

    def read_all(self) -> list[R]:
        with self._lock:
            return self._inner.read_all()


class SynchronizedProgressStore:
    """Checkpoint com uma trava em ``status_of`` e ``mark``.

    Use um único decorador por checkpoint (veja o módulo): dois decoradores sobre o
    mesmo armazenamento não se excluem e perdem marcas.
    """

    def __init__(self, inner: ProgressStore) -> None:
        self._inner = inner
        self._lock = threading.Lock()

    def status_of(self, stage: str, unit: str) -> ProgressStatus | None:
        with self._lock:
            return self._inner.status_of(stage, unit)

    def mark(
        self, stage: str, unit: str, status: ProgressStatus, reason: str | None = None
    ) -> None:
        with self._lock:
            self._inner.mark(stage, unit, status, reason)

    def close(self) -> None:
        """Fecha o checkpoint decorado, se ele tiver ``close``, sob a mesma trava."""
        close = getattr(self._inner, "close", None)
        if close is not None:
            with self._lock:
                close()


class SynchronizedRunLogger:
    """Log de execução com uma trava em ``info`` e ``failure``.

    Use um único decorador por logger (veja o módulo). ``timing`` só existe se o
    logger decorado a tiver.
    """

    def __init__(self, inner: RunLogger) -> None:
        self._inner = inner
        self._lock = threading.Lock()

    def info(self, message: str) -> None:
        with self._lock:
            self._inner.info(message)

    def warning(self, message: str) -> None:
        with self._lock:
            self._inner.warning(message)

    def failure(self, unit: str, reason: str) -> None:
        with self._lock:
            self._inner.failure(unit, reason)

    def __getattr__(self, name: str) -> Callable[..., None]:
        if name not in _LOGGER_OPTIONAL:
            raise AttributeError(name)
        return _optional_method(self._inner, self._lock, name, _LOGGER_OPTIONAL)
