"""Regra: a razão de imports não resolvidos sobre arestas medidas está dentro do corte (G4)."""

from collections import defaultdict
from typing import Final

from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.extractability import ExtractabilityRow, extractability_rows
from revarq.domain.validation.violation import Violation

__all__ = ["UnresolvedRatioWithinLimit"]

_FILE: Final = "nao_resolvidos.csv"


class UnresolvedRatioWithinLimit:
    """Confere o registro dos não resolvidos e o corte ``[study] unresolved_ratio_max``.

    Para cada repositório com dados de snapshot: (1) todo snapshot com arestas ou módulos
    tem o registro completo, uma linha por tipo (L14); (2) a razão ``(workspace + alias) /
    arestas medidas``, agregada nos snapshots, não passa do corte (L13, G4). O motivo de
    contar só ``workspace`` e ``alias`` está em ``extractability``.
    """

    code = "unresolved_ratio_within_limit"

    def __init__(self, maximum: float = 0.3) -> None:
        self._maximum = maximum

    def check(self, dataset: ContractDataset) -> list[Violation]:
        violations = self._missing_logs(dataset)
        for row in extractability_rows(dataset):
            problem = self._ratio_problem(row)
            if problem is not None:
                violations.append(Violation(self.code, _FILE, row.repo_id.value, problem))
        return sorted(violations, key=lambda violation: (violation.key, violation.message))

    def _ratio_problem(self, row: ExtractabilityRow) -> str | None:
        ratio = row.ratio
        if ratio is None or ratio <= self._maximum:
            return None
        counts = f"{row.unresolved}/{row.measured_edges}"
        if row.measured_edges == 0:
            return (
                f"{row.unresolved} unresolved imports and 0 measured edges, limit {self._maximum}"
            )
        return f"unresolved/measured = {counts} = {ratio:.3f} exceeds the limit {self._maximum}"

    def _missing_logs(self, dataset: ContractDataset) -> list[Violation]:
        kinds: defaultdict[tuple[RepoId, int], set[UnresolvedKind]] = defaultdict(set)
        for log in dataset.unresolved_imports:
            kinds[(log.repo_id, log.window)].add(log.kind)
        snapshots = {(row.repo_id, row.window) for row in dataset.snapshot_edges}
        snapshots |= {(row.repo_id, row.window) for row in dataset.snapshot_modules}
        found = []
        for repo, window in sorted(snapshots, key=lambda pair: (pair[0].value, pair[1])):
            present = kinds.get((repo, window), set())
            if present != set(UnresolvedKind):
                found.append(Violation(self.code, _FILE, repo.value, _log_message(window, present)))
        return found


def _log_message(window: int, present: set[UnresolvedKind]) -> str:
    if not present:
        return f"W{window}: no unresolved-imports log (L14)"
    names = ", ".join(sorted(kind.value for kind in present))
    return f"W{window}: incomplete unresolved-imports log (only: {names})"
