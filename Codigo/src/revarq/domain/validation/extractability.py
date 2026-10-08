"""Extratibilidade por repositório: razão entre imports não resolvidos e arestas medidas.

Decisões (protocolo 5.6, L13, G4):

- **Medidas** são as arestas ``intra`` e ``entre`` (as duas pontas têm módulo, as que alimentam as
  respostas de acoplamento). ``ignorada`` não conta.
- **Não resolvidos** da razão são os dos tipos ``workspace`` e ``alias``: imports internos que
  deveriam virar aresta e não viraram. O tipo ``externo`` fica **fora**: reúne pacotes npm
  legítimos (``react``) e alvos relativos inexistentes, e incluí-los reprovaria qualquer
  repositório TypeScript por motivo que não é falha do extrator. Ele continua gravado e aparece
  no relatório.
- A razão é **agregada nos snapshots** do repositório (soma dos não resolvidos sobre a soma
  das arestas medidas), então uma janela atípica não decide sozinha.
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field

from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind
from revarq.domain.validation.contract_dataset import ContractDataset

__all__ = ["ExtractabilityRow", "extractability_rows"]


@dataclass(frozen=True, slots=True)
class ExtractabilityRow:
    """Contagens de um repositório. ``language`` é ``None`` se ele não consta em ``repos``."""

    repo_id: RepoId
    language: Language | None
    snapshots: int
    measured_edges: int
    workspace: int
    alias: int
    external: int

    @property
    def unresolved(self) -> int:
        """Não resolvidos que entram na razão: ``workspace`` e ``alias``."""
        return self.workspace + self.alias

    @property
    def ratio(self) -> float | None:
        """``None`` sem nada a medir (0/0); ``inf`` com não resolvidos e nenhuma aresta."""
        if self.measured_edges > 0:
            return self.unresolved / self.measured_edges
        return None if self.unresolved == 0 else math.inf


@dataclass(slots=True)
class _Tally:
    windows: set[int] = field(default_factory=set)
    measured: int = 0
    workspace: int = 0
    alias: int = 0
    external: int = 0


def extractability_rows(data: ContractDataset) -> tuple[ExtractabilityRow, ...]:
    """Uma linha por repositório que tem dados de snapshot, ordenada por ``repo_id``."""
    tallies: defaultdict[RepoId, _Tally] = defaultdict(_Tally)
    _count_edges(tallies, data)
    for module in data.snapshot_modules:
        tallies[module.repo_id].windows.add(module.window)
    for log in data.unresolved_imports:
        tally = tallies[log.repo_id]
        tally.windows.add(log.window)
        _add_log(tally, log.kind, log.count)
    languages = {record.repo_id: record.language for record in data.repositories}
    return tuple(
        ExtractabilityRow(
            repo,
            languages.get(repo),
            len(tally.windows),
            tally.measured,
            tally.workspace,
            tally.alias,
            tally.external,
        )
        for repo, tally in sorted(tallies.items(), key=lambda item: item[0].value)
    )


def _count_edges(tallies: defaultdict[RepoId, _Tally], data: ContractDataset) -> None:
    for edge in data.snapshot_edges:
        tally = tallies[edge.repo_id]
        tally.windows.add(edge.window)
        if edge.kind is not SnapshotEdgeKind.IGNORED:
            tally.measured += 1


def _add_log(tally: _Tally, kind: UnresolvedKind, count: int) -> None:
    if kind is UnresolvedKind.WORKSPACE:
        tally.workspace += count
    elif kind is UnresolvedKind.ALIAS:
        tally.alias += count
    else:
        tally.external += count
