"""Decorator que limita e repete as operações de rede do checkout."""

import random
from collections.abc import Callable
from pathlib import Path

from revarq.adapters.vcs.git.network_gate import NetworkGate
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.clock import Sleeper
from revarq.ports.repository_checkout import RepositoryCheckout

__all__ = ["ResilientCheckout"]


class ResilientCheckout:
    """Só ``checkout`` toca a rede (clone, fetch e blobs sob demanda), então só ele
    passa pelo portão de concorrência e pela repetição; ``tracked_files`` e o resto
    seguem direto para o ``inner``, em paralelo.

    O portão (``NetworkGate``) é solto durante a espera do backoff, para não segurar a
    vaga de quem está dormindo. Outros componentes que tocam a rede (a extração local ao
    diff) recebem o mesmo ``network`` para dividir o limite. Seguro para várias threads.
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
        self._inner = inner
        self._network = NetworkGate(
            sleeper,
            concurrency=concurrency,
            max_attempts=max_attempts,
            base_delay=base_delay,
            max_delay=max_delay,
            jitter=jitter,
        )

    @property
    def network(self) -> NetworkGate:
        return self._network

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        return self._network.run(lambda: self._inner.checkout(repo, sha))

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return self._inner.tracked_files(path)
