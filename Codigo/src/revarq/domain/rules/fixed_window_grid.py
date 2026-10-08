"""Grade de janelas fixas de calendário, a mesma para todos os repositórios (D3, D8, 6.6)."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from revarq.domain.errors import ContractViolation
from revarq.domain.models.timestamps import require_aware

__all__ = ["FixedWindowGrid"]


@dataclass(frozen=True, slots=True)
class FixedWindowGrid:
    """``count`` janelas contíguas de ``days`` dias, terminando no fim do dia ``end`` (UTC).

    Convenção ``(início, fim]``, aberta à esquerda e fechada à direita, tudo em UTC. Seja
    ``limite = end + 1 dia, às 00:00 UTC``: a janela ``k`` (de 1 a ``count``) cobre
    ``(limite - (count - k + 1) * days, limite - (count - k) * days]``. O instante exato do fim
    de uma janela pertence a ela; o do início, à anterior. Como a aritmética é em UTC, horário
    de verão não influencia as fronteiras.
    """

    end: date
    days: int = 30
    count: int = 24

    def __post_init__(self) -> None:
        if isinstance(self.end, datetime) or not isinstance(self.end, date):
            raise ContractViolation("window grid end must be a date, not a datetime")
        if isinstance(self.days, bool) or self.days < 1:
            raise ContractViolation(f"window grid days must be >= 1, got {self.days}")
        if isinstance(self.count, bool) or self.count < 1:
            raise ContractViolation(f"window grid count must be >= 1, got {self.count}")

    def windows(self) -> tuple[int, ...]:
        """Os números das janelas, de 1 a ``count``."""
        return tuple(range(1, self.count + 1))

    def bounds(self, window: int) -> tuple[datetime, datetime]:
        """Início (exclusivo) e fim (inclusivo) da janela ``window``."""
        self._require_known(window)
        step = timedelta(days=self.days)
        end = self._limit() - (self.count - window) * step
        return end - step, end

    def snapshot_moment(self, window: int) -> datetime:
        """O instante do snapshot de código: o fim da janela."""
        return self.bounds(window)[1]

    def span(self) -> tuple[datetime, datetime]:
        """Início (exclusivo) da primeira janela e fim (inclusivo) da última."""
        return self.bounds(1)[0], self.bounds(self.count)[1]

    def window_of(self, moment: datetime) -> int | None:
        """A janela que contém ``moment``, ou ``None`` se ele cai fora da grade."""
        require_aware(moment, "moment")
        start, end = self.span()
        instant = moment.astimezone(UTC)
        if not start < instant <= end:
            return None
        elapsed = instant - start
        step = timedelta(days=self.days)
        # o piso de (decorrido - 1 µs) faz o fim exato da janela ficar nela
        return (elapsed - timedelta(microseconds=1)) // step + 1

    def _limit(self) -> datetime:
        return datetime.combine(self.end + timedelta(days=1), time(), tzinfo=UTC)

    def _require_known(self, window: int) -> None:
        if isinstance(window, bool) or not 1 <= window <= self.count:
            raise ContractViolation(f"unknown window: {window}")
