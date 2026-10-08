"""Fake em memória da porta ``PullRequestStore``, com a mesma garantia dos adaptadores."""

import threading
from collections.abc import Sequence
from dataclasses import replace

from revarq.domain.errors import PermanentError
from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["InMemoryPullRequestStore"]


class InMemoryPullRequestStore:
    """Guarda cada PR com as linhas filhas; ``fail_on`` faz ``save`` desse PR falhar.

    A falha acontece antes de gravar qualquer coisa, como na transação do SQLite: o PR nunca
    aparece sem os filhos.
    """

    def __init__(self, fail_on: int | None = None) -> None:
        self.bundles: dict[tuple[RepoId, int], PullRequestBundle] = {}
        self.saved_order: list[int] = []
        self.fail_on = fail_on
        self._lock = threading.Lock()

    def records_of(self, repo: RepoId) -> list[PullRequestRecord]:
        with self._lock:
            found = [b.pull_request for (r, _), b in self.bundles.items() if r == repo]
        return sorted(found, key=lambda record: record.pr_id)

    def read_all(self) -> list[PullRequestRecord]:
        with self._lock:
            records = [bundle.pull_request for bundle in self.bundles.values()]
        return sorted(records, key=lambda record: (record.repo_id.value, record.pr_id))

    def save(self, bundle: PullRequestBundle) -> None:
        record = bundle.pull_request
        if record.pr_id == self.fail_on:
            raise PermanentError(f"injected failure while saving PR {record.pr_id}")
        with self._lock:
            self.bundles[(record.repo_id, record.pr_id)] = bundle
            self.saved_order.append(record.pr_id)

    def update_records(self, repo: RepoId, records: Sequence[PullRequestRecord]) -> None:
        with self._lock:
            kept = {key: bundle for key, bundle in self.bundles.items() if key[0] != repo}
            for record in records:
                key = (repo, record.pr_id)
                kept[key] = replace(self.bundles[key], pull_request=record)
            self.bundles = kept

    def remove_repository(self, repo: RepoId) -> None:
        with self._lock:
            self.bundles = {k: b for k, b in self.bundles.items() if k[0] != repo}
