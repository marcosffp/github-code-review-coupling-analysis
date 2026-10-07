"""Roda grupos de trabalho em paralelo e devolve os resultados na ordem da entrada."""

import threading
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed

from revarq.application.unit_of_work import RunSummary
from revarq.domain.errors import ContractViolation

__all__ = ["merge_summaries", "run_groups"]


def run_groups[G, T](
    groups: Sequence[G], body: Callable[[G], T], max_workers: int, *, name: str = "revarq"
) -> list[T]:
    """Aplica ``body`` a cada grupo e devolve os resultados na ordem de ``groups``.

    Com ``max_workers == 1`` roda em série e a primeira exceção sobe na hora. Com mais workers,
    grupos diferentes rodam ao mesmo tempo; um erro inesperado aborta: nenhum grupo novo começa,
    os que estão rodando terminam, e o erro do primeiro grupo da entrada (não do primeiro a
    falhar) é relançado. Dentro de um grupo, ``body`` é quem cuida da ordem das unidades.
    """
    if max_workers < 1:
        raise ContractViolation(f"max_workers must be >= 1, got {max_workers}")
    if max_workers == 1:
        return [body(group) for group in groups]
    return _run_parallel(groups, body, max_workers, name)


def _run_parallel[G, T](
    groups: Sequence[G], body: Callable[[G], T], max_workers: int, name: str
) -> list[T]:
    aborted = threading.Event()
    results: dict[int, T] = {}
    errors: dict[int, BaseException] = {}

    def guarded(index: int) -> None:
        if aborted.is_set():
            return
        try:
            results[index] = body(groups[index])
        except BaseException as error:  # repassada ao chamador depois que tudo parar
            aborted.set()
            errors[index] = error

    with ThreadPoolExecutor(
        max_workers=min(max_workers, max(1, len(groups))), thread_name_prefix=name
    ) as pool:
        try:
            for future in as_completed(
                [pool.submit(guarded, index) for index in range(len(groups))]
            ):
                future.result()
        except BaseException:
            aborted.set()  # por exemplo, Ctrl+C na thread principal: nada novo começa
            raise
    if errors:
        raise errors[min(errors)]
    return [results[index] for index in range(len(groups))]


def merge_summaries(summaries: Iterable[RunSummary]) -> RunSummary:
    """Junta os resumos na ordem recebida, sem reordenar as unidades."""
    parts = list(summaries)
    return RunSummary(
        tuple(unit for part in parts for unit in part.completed),
        tuple(unit for part in parts for unit in part.skipped),
        tuple(unit for part in parts for unit in part.failed),
    )
