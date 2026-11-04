"""Porta das pistas de trabalho: uma thread dedicada por conta/token."""

from datetime import datetime
from typing import Protocol

__all__ = ["LaneSource"]


class LaneSource(Protocol):
    """Quem sabe quais pistas existem e em que estado estão. Nenhum método revela o token."""

    def lanes(self) -> tuple[str, ...]:
        """Pistas habilitadas, em ordem; as que a execução não usa de início ficam de reserva."""
        ...

    def bind(self, lane: str) -> None:
        """Dedica a thread que chama a esta pista."""
        ...

    def alive(self, lane: str) -> bool:
        """``False`` quando todos os tokens da pista foram desabilitados (não volta)."""
        ...

    def ready_at(self, lane: str, now: datetime) -> datetime | None:
        """``None`` se a pista atende agora; senão, o instante em que volta."""
        ...

    def label(self, lane: str) -> str:
        """Texto seguro para log (``lane tk-<id>``): diz quem trabalhou sem expor o token."""
        ...

    def unit_done(self, lane: str) -> None:
        """Conta uma unidade concluída pela pista."""
        ...
