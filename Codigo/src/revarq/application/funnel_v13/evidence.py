"""Evidências do funil v1.3 de um candidato, obtidas sob demanda e memoizadas."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import cached_property
from typing import Protocol

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.ports.merged_count import MergedCountSource
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.repository_info import RepositoryInfoSource

__all__ = [
    "COLLECT_AFTER",
    "COLLECT_UNTIL",
    "COUNT_FIRST",
    "COUNT_LAST",
    "STUDY_END",
    "STUDY_START",
    "CandidateEvidence",
    "GitHubCandidateEvidence",
    "PairInputs",
    "PullRequestHarvest",
    "StructuralMeasures",
    "StructureFn",
    "structural_from_assessment",
]

STUDY_START = datetime(2023, 7, 1, tzinfo=UTC)
STUDY_END = datetime(2026, 10, 24, tzinfo=UTC)  # exclusivo: fim da janela 2026-10-23 inclusive

# O período é [STUDY_START, STUDY_END). O qualificador ``merged:`` do GitHub tem resolução de
# segundo e é inclusivo nas duas pontas; a contagem usa ``[início, corte - 1 s]``. A coleta de PRs
# filtra ``(início, fim]``, então começa 1 s antes do início para incluir quem fechou no instante
# exato do início.
COUNT_FIRST = STUDY_START
COUNT_LAST = STUDY_END - timedelta(seconds=1)
COLLECT_AFTER = STUDY_START - timedelta(seconds=1)
COLLECT_UNTIL = COUNT_LAST


@dataclass(frozen=True, slots=True)
class PullRequestHarvest:
    """Coleta completa de PRs: ``total`` buscados mais os descartados após o reparo (ilegíveis no
    A3) e ``readable`` sem truncamento ou defeito."""

    total: int
    readable: int
    human_authored: int


@dataclass(frozen=True, slots=True)
class PairInputs:
    """Os insumos brutos dos pares ``(x_k, g_{k+1})`` da RQ4, gravados como evidência.

    ``reviewed_by_window[k - 1]`` são os PRs revisados da janela ``k`` (13 valores) e
    ``edges_by_snapshot[k]`` é ``E_k`` do snapshot ``S_k`` (14 valores, de ``S_0`` a ``S_13``),
    ``None`` se o snapshot falta ou a cobertura de parse é menor que 90%. Com eles, ``n_min`` e
    ``k_min`` das sensibilidades (7.3) são reavaliados sem nova extração.
    """

    reviewed_by_window: tuple[int, ...]
    edges_by_snapshot: tuple[int | None, ...]


@dataclass(frozen=True, slots=True)
class StructuralMeasures:
    """Medidas do snapshot final para S1, S2 e A2 (``None`` = não medido)."""

    modules: int | None
    modules_with_instability: int | None
    cross_edges: int | None
    production_files: int | None
    parsed_files: int | None
    edges: int | None
    unresolved_edges: int | None
    valid_pairs: int | None
    failure: str | None = None
    production_loc: int | None = None
    pairs: PairInputs | None = None
    pair_failure: str | None = None


type StructureFn = Callable[[tuple[PullRequest, ...]], StructuralMeasures]


class CandidateEvidence(Protocol):
    """Cada método pode custar chamadas à API ou ao disco; a implementação memoiza."""

    def metadata(self) -> RepositoryMetadata: ...

    def merged_pr_count(self) -> int:
        """T6: PRs mesclados na janela, na branch padrão e de qualquer autor."""
        ...

    def harvest(self) -> PullRequestHarvest:
        """Ramo Q: coleta completa de PRs, com reparo de truncados antes de contá-los."""
        ...

    def structure(self) -> StructuralMeasures:
        """Ramo L: clone, snapshots e extração (custo local)."""
        ...


class GitHubCandidateEvidence:
    """``CandidateEvidence`` sobre as portas do GitHub; a estrutura vem de uma função injetada."""

    def __init__(  # noqa: PLR0913, PLR0917 - cada fonte é uma dependência distinta
        self,
        repo: RepoId,
        info: RepositoryInfoSource,
        counts: MergedCountSource,
        pull_requests: PullRequestSource,
        bots: BotDetector,
        ai_agents: AiAgentDetector,
        measure_structure: StructureFn,
    ) -> None:
        self._repo = repo
        self._info = info
        self._counts = counts
        self._pull_requests = pull_requests
        self._bots = bots
        self._ai_agents = ai_agents
        self._measure_structure = measure_structure

    def metadata(self) -> RepositoryMetadata:
        return self._metadata

    def merged_pr_count(self) -> int:
        return self._merged_pr_count

    def harvest(self) -> PullRequestHarvest:
        return self._harvest

    def structure(self) -> StructuralMeasures:
        return self._structure

    @cached_property
    def _metadata(self) -> RepositoryMetadata:
        return self._info.metadata(self._repo)

    @cached_property
    def _merged_pr_count(self) -> int:
        # a mesma branch da coleta de PRs: T6 nunca conta o que a coleta não traz
        branch = self._metadata.default_branch
        return self._counts.merged_count_between(self._repo, COUNT_FIRST, COUNT_LAST, branch)

    @cached_property
    def _prs(self) -> tuple[PullRequest, ...]:
        branch = self._metadata.default_branch
        return self._pull_requests.merged_between(self._repo, branch, COLLECT_AFTER, COLLECT_UNTIL)

    @cached_property
    def _harvest(self) -> PullRequestHarvest:
        prs = self._prs
        automated = (
            pr.author is None
            or self._bots.is_bot(pr.author)
            or self._ai_agents.is_ai_agent(pr.author)
            or pr.author.login.lower() == "ghost"
            for pr in prs
        )
        readable = sum(not pr.truncated for pr in prs)
        return PullRequestHarvest(len(prs), readable, sum(not flag for flag in automated))

    @cached_property
    def _structure(self) -> StructuralMeasures:
        return self._measure_structure(self._prs)


def structural_from_assessment(assessment: StructureAssessment) -> StructuralMeasures:
    """Traduz a medição do snapshot final para as entradas de S1, S2 e A2.

    ``valid_pairs`` só existe depois dos 14 snapshots intermediários, medidos por
    ``IntermediateSnapshots`` só para quem passou nos demais critérios da RQ4; sem eles fica
    vazio (A2 ``INDETERMINADO``).
    """
    measures = assessment.measures
    if measures is None:
        return StructuralMeasures(
            None, None, None, None, None, None, None, None, assessment.failure
        )
    # Cobertura de parse: Python informa os arquivos que não leu; o dependency-cruiser (TypeScript)
    # não informa leitura por arquivo, então lá ela conta como total. Desvio documentado do S2
    # (docs/etapas.md). O corte de 50% de não resolvidas vale para as duas linguagens.
    parsed = measures.production_files - measures.unparsed_files
    return StructuralMeasures(
        modules=measures.module_count,
        modules_with_instability=(
            measures.module_count
            if measures.modules_with_cross_edge is None
            else measures.modules_with_cross_edge
        ),
        cross_edges=measures.cross_edges,
        production_files=measures.production_files,
        parsed_files=parsed,
        edges=measures.measured_edges,
        unresolved_edges=measures.unresolved_imports,
        valid_pairs=None,
        production_loc=measures.production_loc,
    )
