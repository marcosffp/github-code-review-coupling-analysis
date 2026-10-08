"""Fontes falsas do mundo do censo: contam o que cada PR custou e falham sob comando."""

import threading
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from pathlib import Path

from revarq.domain.errors import PermanentError
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.search_tally import SearchTally
from tests.fakes.fake_github import FakePullRequestSource

__all__ = ["CensusPullRequestSource", "FailingCheckout", "continuation_pages"]

_CONNECTION_PAGE = 100
_RENDEZVOUS_SECONDS = 30.0


def continuation_pages(pr: PullRequest) -> int:
    """Páginas extras que a fonte real busca para completar as conexões com mais de 100 itens."""
    sizes = (
        len(pr.files),
        len(pr.reviews),
        len(pr.review_comments),
        len(pr.conversation_comments),
        len(pr.commits),
    )
    return sum(max(0, -(-size // _CONNECTION_PAGE) - 1) for size in sizes)


class CensusPullRequestSource(FakePullRequestSource):
    """Conta quantas vezes cada PR de cada repositório foi buscado e as páginas de continuação.

    ``fetched`` é o "custo de API" do teste de retomada: um PR conhecido (já gravado) não pode
    ser buscado de novo. Com ``rendezvous``, a primeira busca de cada repositório espera as dos
    outros (``threading.Barrier``): só passa se as unidades rodarem de fato ao mesmo tempo.
    """

    def __init__(
        self,
        prs: Mapping[RepoId, Sequence[PullRequest]],
        tally: SearchTally | None = None,
        *,
        rendezvous: int = 0,
    ) -> None:
        super().__init__(prs, tally)
        self.fetched: Counter[tuple[RepoId, int]] = Counter()
        self.pages = 0
        self.searches: Counter[RepoId] = Counter()
        self._lock = threading.Lock()
        self._barrier = threading.Barrier(rendezvous) if rendezvous > 1 else None
        self._arrived: set[RepoId] = set()

    def merged_between(
        self,
        repo: RepoId,
        base_branch: str,
        start: datetime,
        end: datetime,
        *,
        known: Collection[int] = (),
    ) -> tuple[PullRequest, ...]:
        self._meet(repo)
        with self._lock:
            found = super().merged_between(repo, base_branch, start, end, known=known)
            self.searches[repo] += 1
            for pr in found:
                self.fetched[(repo, pr.number)] += 1
                self.pages += continuation_pages(pr)
        return found

    def _meet(self, repo: RepoId) -> None:
        if self._barrier is None:
            return
        with self._lock:
            first = repo not in self._arrived
            self._arrived.add(repo)
        if first:
            self._barrier.wait(timeout=_RENDEZVOUS_SECONDS)


class FailingCheckout:
    """Delega ao checkout; os commits em ``fail_on`` levantam ``PermanentError``.

    Falhar o checkout do release que fecha uma janela interrompe a coleta de um repositório
    no meio: os PRs das janelas anteriores já estão gravados.
    """

    def __init__(self, inner: RepositoryCheckout) -> None:
        self._inner = inner
        self.fail_on: set[tuple[RepoId, Sha]] = set()
        self.failures = 0

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        if (repo, sha) in self.fail_on:
            self.failures += 1
            raise PermanentError(f"injected checkout failure for {repo} at {sha}")
        return self._inner.checkout(repo, sha)

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return self._inner.tracked_files(path)
