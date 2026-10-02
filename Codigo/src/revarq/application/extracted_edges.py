"""Arestas extraídas pela etapa 5, distinguindo "não extraído" de "sem arestas"."""

from collections import defaultdict
from collections.abc import Sequence

from revarq.application.stages.extract_edges import ExtractEdges
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.progress_store import ProgressStore

__all__ = ["ExtractedEdges"]


class ExtractedEdges:
    """Consulta as arestas gravadas, com o checkpoint da etapa 5 como fonte de verdade.

    Um commit sem linhas em ``arestas_Pn.csv`` pode ser um commit sem dependências
    internas (extraído, com zero arestas) ou um commit que a etapa 5 ainda não extraiu.
    Só o checkpoint separa os dois casos.
    """

    def __init__(self, progress: ProgressStore, edges: Sequence[EdgeRecord]) -> None:
        self._progress = progress
        self._by_commit = _group(edges)
        self._extractors = _extractors(edges)

    def at(self, repo: RepoId, sha: Sha) -> tuple[EdgeRecord, ...] | None:
        """Linhas do commit, possivelmente vazias; ``None`` se ele não foi extraído."""
        unit = f"{repo}@{sha}"
        if self._progress.status_of(ExtractEdges.STAGE, unit) is not ProgressStatus.OK:
            return None
        return tuple(self._by_commit.get((repo, sha), ()))

    def extractor_of(self, repo: RepoId) -> str | None:
        """Nome do extrator de qualquer linha do repositório; ``None`` se não há nenhuma."""
        return self._extractors.get(repo)


def _group(edges: Sequence[EdgeRecord]) -> dict[tuple[RepoId, Sha], list[EdgeRecord]]:
    grouped: defaultdict[tuple[RepoId, Sha], list[EdgeRecord]] = defaultdict(list)
    for record in edges:
        grouped[(record.repo_id, record.commit_sha)].append(record)
    return dict(grouped)


def _extractors(edges: Sequence[EdgeRecord]) -> dict[RepoId, str]:
    """O menor nome por repositório, para o resultado não depender da ordem do arquivo."""
    found: dict[RepoId, str] = {}
    for record in edges:
        found[record.repo_id] = min(record.extractor, found.get(record.repo_id, record.extractor))
    return found
