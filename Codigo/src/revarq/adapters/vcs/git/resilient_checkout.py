"""Decorator que limita e repete as operações de rede do checkout."""

import random
import threading
from collections.abc import Callable
from pathlib import Path

from revarq.adapters.vcs.git.transient_git_error import is_transient_git_error
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.clock import Sleeper
from revarq.ports.repository_checkout import RepositoryCheckout

__all__ = ["ResilientCheckout"]

_MAX_EXPONENT = 30  # evita overflow de float; o teto real é max_delay


class ResilientCheckout:
    """Só ``checkout`` toca a rede (clone, fetch e blobs sob demanda), então só ele
    passa pelo portão de concorrência e pela repetição; ``tracked_files`` e o resto
    seguem direto para o ``inner``, em paralelo.

    O portão é solto durante a espera do backoff, para não segurar a vaga de quem
    está dormindo. Seguro para várias threads: só guarda configuração imutável e
    o semáforo.
    """

    def __init__(  # noqa: PLR0913 - dependências e limites de uma política só
        self,
        inner: RepositoryCheckout,
        sleeper: Sleeper,
        *,
        concurrency: int,
        max_attempts: int,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        if concurrency < 1:
            raise ContractViolation(f"concurrency must be >= 1, got {concurrency}")
        if max_attempts < 1:
            raise ContractViolation(f"max_attempts must be >= 1, got {max_attempts}")
        if base_delay < 0 or max_delay < 0:
            raise ContractViolation("base_delay and max_delay must be >= 0")
        self._inner = inner
        self._sleeper = sleeper
        self._gate = threading.BoundedSemaphore(concurrency)
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._jitter = jitter

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        attempt = 1
        while True:
            try:
                return self._once(repo, sha)
            except PermanentError as error:
                if attempt >= self._max_attempts or not is_transient_git_error(str(error)):
                    raise
            self._sleeper.sleep(self._delay(attempt - 1))
            attempt += 1

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return self._inner.tracked_files(path)

    def _once(self, repo: RepoId, sha: Sha) -> Path:
        with self._gate:
            return self._inner.checkout(repo, sha)

    def _delay(self, retry: int) -> float:
        jitter = self._jitter()
        if not 0.0 <= jitter <= 1.0:
            raise ContractViolation(f"jitter must be within [0, 1], got {jitter}")
        exponent = min(retry, _MAX_EXPONENT)
        return min(self._max_delay, self._base_delay * 2.0**exponent) * (0.5 + jitter / 2)
