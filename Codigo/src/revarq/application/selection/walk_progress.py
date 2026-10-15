"""Resumo de progresso do percurso: rejeições por critério e aceitos, a cada lote avaliado."""

import threading
from collections import Counter
from typing import Final

from revarq.domain.models.language import Language
from revarq.ports.run_logger import RunLogger

__all__ = ["WalkProgress"]

SUMMARY_EVERY: Final = 100
WARN_AFTER: Final = 500
_TOP: Final = 5


class WalkProgress:
    """Conta os veredictos de uma linguagem e os resume no log; só observa, não decide nada.

    A cada ``SUMMARY_EVERY`` candidatos avaliados registra os ``_TOP`` critérios que mais
    rejeitam e os aceitos até ali; uma única vez, ao passar de ``WARN_AFTER`` avaliados sem
    nenhum aceito, avisa para conferir o critério que mais rejeita. Seguro entre threads.
    """

    def __init__(self, language: Language, logger: RunLogger) -> None:
        self._language = language
        self._logger = logger
        self._lock = threading.Lock()
        self._rejections: Counter[str] = Counter()
        self._evaluated = 0
        self._accepted = 0
        self._warned = False

    def record(self, rejected_by: str | None) -> None:
        """Registra um candidato avaliado: o código que o reprovou, ou ``None`` se aceito."""
        with self._lock:
            self._evaluated += 1
            if rejected_by is None:
                self._accepted += 1
            else:
                self._rejections[rejected_by] += 1
            if self._evaluated % SUMMARY_EVERY == 0:
                self._logger.info(self._summary())
            if self._evaluated > WARN_AFTER and self._accepted == 0 and not self._warned:
                self._warned = True
                self._logger.warning(self._warning())

    def _summary(self) -> str:
        top = ", ".join(f"{code}={count}" for code, count in self._rejections.most_common(_TOP))
        return (
            f"{self._language.value}: {self._evaluated} evaluated, {self._accepted} accepted; "
            f"top rejections: {top or 'none'}"
        )

    def _warning(self) -> str:
        worst = self._rejections.most_common(1)
        culprit = f"{worst[0][0]} ({worst[0][1]} rejections)" if worst else "none"
        return (
            f"{self._language.value}: {self._evaluated} candidates evaluated and none accepted; "
            f"check the criterion that rejects the most: {culprit}"
        )
