"""Contadores por thread: atribuem cada pedido e cada espera ao candidato que os causou."""

import threading

from revarq.ports.request_activity import ActivitySnapshot

__all__ = ["ThreadActivity"]


class ThreadActivity:
    """Cada thread vê só o que ela mesma fez, então não precisa de trava. O mesmo candidato roda
    inteiro em uma thread (uma unidade de trabalho), e por isso a diferença entre duas leituras
    é exatamente o custo dele, mesmo com várias threads em paralelo."""

    def __init__(self) -> None:
        self._local = threading.local()

    def count(self, resource: str) -> None:
        counts = self._counts()
        key = {"graphql": "graphql", "search": "search"}.get(resource, "rest")
        counts[key] += 1

    def count_discard(self) -> None:
        """Uma entidade descartada e registrada (a diferença entre leituras é o descarte)."""
        self._discards()[0] += 1

    def add_wait(self, seconds: float) -> None:
        self._waits()[0] += seconds

    def snapshot(self) -> ActivitySnapshot:
        counts = self._counts()
        return ActivitySnapshot(
            counts["graphql"],
            counts["rest"],
            counts["search"],
            self._waits()[0],
            self._discards()[0],
        )

    def _counts(self) -> dict[str, int]:
        counts: dict[str, int] | None = getattr(self._local, "counts", None)
        if counts is None:
            counts = {"graphql": 0, "rest": 0, "search": 0}
            self._local.counts = counts
        return counts

    def _waits(self) -> list[float]:
        waits: list[float] | None = getattr(self._local, "waits", None)
        if waits is None:
            waits = [0.0]
            self._local.waits = waits
        return waits

    def _discards(self) -> list[int]:
        discards: list[int] | None = getattr(self._local, "discards", None)
        if discards is None:
            discards = [0]
            self._local.discards = discards
        return discards
