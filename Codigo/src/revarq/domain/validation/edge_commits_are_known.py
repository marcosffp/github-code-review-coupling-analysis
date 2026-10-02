"""Regra 3.9: todo commit de aresta é de uma release ou de um delta do mesmo repositório."""

from collections import Counter

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["EdgeCommitsAreKnown"]

_FILE = "arestas.csv"

type _RepoCommit = tuple[RepoId, Sha]


class EdgeCommitsAreKnown:
    code = "edge_commits_are_known"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        known = _known_commits(dataset)
        unknown = Counter(
            (edge.repo_id, edge.commit_sha)
            for edge in dataset.edges
            if (edge.repo_id, edge.commit_sha) not in known
        )
        ordered = sorted(unknown.items(), key=lambda item: (item[0][0].value, item[0][1].value))
        return [self._violation(repo_id, commit, count) for (repo_id, commit), count in ordered]

    def _violation(self, repo_id: RepoId, commit: Sha, count: int) -> Violation:
        message = f"commit is not a release or delta commit ({count} edge row(s))"
        return Violation(self.code, _FILE, f"{repo_id.value}:{commit.value}", message)


def _known_commits(dataset: ContractDataset) -> set[_RepoCommit]:
    known = {(release.repo_id, release.commit_sha) for release in dataset.releases}
    for delta in dataset.deltas:
        known.add((delta.repo_id, delta.sha_pre))
        known.add((delta.repo_id, delta.sha_pos))
    return known
