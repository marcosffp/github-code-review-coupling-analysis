"""Quando algo observado deixa de valer: o que foi visto antes do fim do período que cobre.

Um resultado que cobre um período (``merged:A..B``, ``history(until: B)``, a contagem de PRs da
janela do estudo) só é final depois de ``B``. Visto antes disso, vence assim que ``B`` passa; visto
depois, vale para sempre. É o que deixa começar a coleta antes do corte do estudo e completá-la
depois, repetindo só o que venceu.
"""

from datetime import datetime

__all__ = ["is_stale"]


def is_stale(horizon: datetime | None, observed_at: datetime, now: datetime) -> bool:
    """Visto antes do fim do período (``horizon``) e esse fim já passou. Sem período, não vence."""
    return horizon is not None and observed_at < horizon <= now
