"""Fail-fast (documento v1.3, seção 8.1): para a etapa quando o mesmo defeito técnico se repete.

Três regras. (a) 5 unidades seguidas com a mesma classe de erro técnico. (b) as últimas 50
unidades com 10 falhas técnicas ou mais. (c) por repositório, mais de 5% de entidades
descartadas: a unidade falha. E uma regra de saída: entrada maior que zero e saída zero sem
nenhum descarte registrado é falha (o defeito da v2, que descartou tudo sem avisar).
"""

import re
import threading
from collections import deque
from dataclasses import dataclass
from typing import Final

from revarq.domain.errors import ContractViolation, FailFastAbort, PermanentError

__all__ = ["FailFastGuard", "FailFastLimits", "error_class"]

_REPO = re.compile(r"[a-z0-9][a-z0-9._-]*[/_]{1,2}[a-z0-9._-]+")
_NUMBER = re.compile(r"\d+")
_SPACE = re.compile(r"\s+")
_CLASS_LENGTH: Final = 80


def error_class(kind: str, message: str) -> str:
    """Agrupa erros do mesmo defeito: o tipo e o começo da mensagem sem números nem nomes.

    ``Expected NAME`` repetido em 83 mil PRs é uma classe só; repositórios e contagens diferentes
    não separam o que é o mesmo defeito.
    """
    text = _SPACE.sub(" ", message.lower()).strip()
    text = _NUMBER.sub("#", _REPO.sub("<repo>", text))
    return f"{kind}: {text[:_CLASS_LENGTH]}"


@dataclass(frozen=True, slots=True)
class FailFastLimits:
    same_class_in_a_row: int = 5
    window: int = 50
    failures_in_window: int = 10
    max_discard_ratio: float = 0.05
    empty_harvests: int = 5

    def __post_init__(self) -> None:
        counts = (
            self.same_class_in_a_row,
            self.window,
            self.failures_in_window,
            self.empty_harvests,
        )
        if any(count < 1 for count in counts) or self.failures_in_window > self.window:
            raise ContractViolation("fail-fast counts must be positive and fit in the window")
        if not 0 <= self.max_discard_ratio <= 1:
            raise ContractViolation("max_discard_ratio must be within [0, 1]")


class FailFastGuard:
    """Observa o resultado técnico de cada unidade; seguro para várias threads.

    ``observe(None)`` é uma unidade sem falha técnica. A ordem de chegada com várias threads
    não é determinística, mas as três regras só olham sequências de falhas, não a ordem exata.
    """

    def __init__(self, limits: FailFastLimits | None = None) -> None:
        self._limits = limits or FailFastLimits()
        self._lock = threading.Lock()
        self._recent: deque[str | None] = deque(maxlen=self._limits.window)
        self._empty_harvests = 0
        self._any_harvest_kept = False
        self._any_discard = False

    def observe(self, failure_class: str | None) -> None:
        """Levanta ``FailFastAbort`` se a unidade fecha a regra (a) ou a (b)."""
        with self._lock:
            self._recent.append(failure_class)
            self._check_in_a_row()
            self._check_window()

    def check_discards(self, repo: str, kept: int, discarded: int) -> None:
        """Regra (c) e a regra de saída. Levanta ``PermanentError`` (a unidade falha) ou aborta."""
        with self._lock:
            self._any_discard = self._any_discard or discarded > 0
            self._any_harvest_kept = self._any_harvest_kept or kept > 0
            total = kept + discarded
            if total and discarded / total > self._limits.max_discard_ratio:
                raise PermanentError(
                    f"{repo}: {discarded} of {total} pull requests were discarded "
                    f"(more than {self._limits.max_discard_ratio:.0%})"
                )
            self._check_empty(repo, kept, discarded)

    def _check_in_a_row(self) -> None:
        need = self._limits.same_class_in_a_row
        tail = list(self._recent)[-need:]
        if len(tail) == need and tail[0] is not None and len(set(tail)) == 1:
            raise FailFastAbort(f"{need} units in a row failed with the same error: {tail[0]}")

    def _check_window(self) -> None:
        failures = [item for item in self._recent if item is not None]
        if len(failures) >= self._limits.failures_in_window:
            raise FailFastAbort(
                f"{len(failures)} technical failures in the last {len(self._recent)} units"
            )

    def _check_empty(self, repo: str, kept: int, discarded: int) -> None:
        if kept == 0 and discarded == 0:
            self._empty_harvests += 1
        if self._empty_harvests >= self._limits.empty_harvests and not (
            self._any_harvest_kept or self._any_discard
        ):
            raise FailFastAbort(
                f"{self._empty_harvests} pull request collections ({repo} the last) returned "
                "nothing and recorded no discard: the query is probably broken"
            )
