"""Regra 3.9: o extrator é único por repositório, em arestas e em acoplamento."""

from collections import defaultdict
from collections.abc import Iterable

from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["ExtractorConsistentPerRepo"]

_EDGES_FILE = "arestas.csv"
_COUPLING_FILE = "acoplamento.csv"


class ExtractorConsistentPerRepo:
    code = "extractor_consistent_per_repo"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        edge_extractors = _extractors_by_repo((e.repo_id, e.extractor) for e in dataset.edges)
        coupling_extractors = _extractors_by_repo(
            (c.repo_id, c.extractor) for c in dataset.couplings
        )
        repos = sorted(edge_extractors.keys() | coupling_extractors.keys(), key=_repo_value)
        violations: list[Violation] = []
        for repo_id in repos:
            in_edges = edge_extractors.get(repo_id, set())
            in_couplings = coupling_extractors.get(repo_id, set())
            violations.extend(self._blank_violations(repo_id, in_edges, in_couplings))
            violations.extend(self._conflict_violations(repo_id, in_edges, in_couplings))
        return violations

    def _blank_violations(
        self, repo_id: RepoId, in_edges: set[str], in_couplings: set[str]
    ) -> list[Violation]:
        return [
            Violation(self.code, file, repo_id.value, "extractor is blank")
            for file, extractors in ((_EDGES_FILE, in_edges), (_COUPLING_FILE, in_couplings))
            if any(_is_blank(name) for name in extractors)
        ]

    def _conflict_violations(
        self, repo_id: RepoId, in_edges: set[str], in_couplings: set[str]
    ) -> list[Violation]:
        named_edges = _non_blank(in_edges)
        named_couplings = _non_blank(in_couplings)
        if len(named_edges | named_couplings) <= 1:
            return []
        names = ", ".join(repr(name) for name in sorted(named_edges | named_couplings))
        message = f"repository has several extractors: {names}"
        return [Violation(self.code, _files(named_edges, named_couplings), repo_id.value, message)]


def _is_blank(name: str) -> bool:
    return name.strip() == ""


def _non_blank(names: set[str]) -> set[str]:
    return {name for name in names if not _is_blank(name)}


def _repo_value(repo_id: RepoId) -> str:
    return repo_id.value


def _extractors_by_repo(pairs: Iterable[tuple[RepoId, str]]) -> dict[RepoId, set[str]]:
    grouped: dict[RepoId, set[str]] = defaultdict(set)
    for repo_id, extractor in pairs:
        grouped[repo_id].add(extractor)
    return grouped


def _files(in_edges: set[str], in_couplings: set[str]) -> str:
    """Arquivo(s) do conflito: só um quando o outro tem no máximo valores já presentes nele."""
    if len(in_edges) > 1 and len(in_couplings) <= 1 and in_edges >= in_couplings:
        return _EDGES_FILE
    if len(in_couplings) > 1 and len(in_edges) <= 1 and in_couplings >= in_edges:
        return _COUPLING_FILE
    return f"{_EDGES_FILE},{_COUPLING_FILE}"
