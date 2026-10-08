"""Portão de concorrência e repetição das operações de rede do git."""

import random
import threading
from collections.abc import Callable

from revarq.adapters.vcs.git.transient_git_error import is_transient_git_error
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.ports.clock import Sleeper

__all__ = ["NetworkGate"]

_MAX_EXPONENT = 30  # evita overflow de float; o teto real é max_delay


class NetworkGate:
    """Limita quantas operações de rede (clone, fetch, blobs sob demanda) rodam ao mesmo
    tempo e repete as que falham por erro passageiro, com backoff exponencial e jitter.

    O portão é solto durante a espera do backoff, para não segurar a vaga de quem está
    dormindo. Seguro para várias threads: só guarda configuração imutável e o semáforo.
    Uma única instância deve ser compartilhada por tudo que toca a rede (o checkout e a
    extração local ao diff), para que o limite valha para o conjunto.
    """

    def __init__(  # noqa: PLR0913 - dependências e limites de uma política só
        self,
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
        self._sleeper = sleeper
        self._gate = threading.BoundedSemaphore(concurrency)
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._jitter = jitter

    def run[T](self, operation: Callable[[], T]) -> T:
        """Executa ``operation`` dentro do portão, repetindo se o erro for passageiro.

        Só ``PermanentError`` com mensagem de falha passageira é repetido; qualquer outro erro
        e o último erro das tentativas esgotadas sobem sem alteração.
        """
        attempt = 1
        while True:
            try:
                return self._once(operation)
            except PermanentError as error:
                if attempt >= self._max_attempts or not is_transient_git_error(str(error)):
                    raise
            self._sleeper.sleep(self._delay(attempt - 1))
            attempt += 1

    def _once[T](self, operation: Callable[[], T]) -> T:
        with self._gate:
            return operation()

    def _delay(self, retry: int) -> float:
        jitter = self._jitter()
        if not 0.0 <= jitter <= 1.0:
            raise ContractViolation(f"jitter must be within [0, 1], got {jitter}")
        exponent = min(retry, _MAX_EXPONENT)
        return min(self._max_delay, self._base_delay * 2.0**exponent) * (0.5 + jitter / 2)
