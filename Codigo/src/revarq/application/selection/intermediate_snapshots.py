"""Os 14 snapshots intermediários e os insumos do A2 (documento v1.3, 3.7 etapa 5 e 6.4).

Só roda para o repositório que já passou, no snapshot final, em todos os critérios da RQ4 menos o
A2: do contrário o custo (até 14 extrações) não mudaria a decisão. Para cada ``S_k`` (``k`` de 0 a
13, ``T_k = 2023-07-01 + 90 k`` dias) pega o último commit com data **estritamente anterior** a
``T_k``, extrai as arestas com o layout congelado do snapshot final e conta as arestas entre
módulos (``E_k``). Um snapshot com cobertura de parse abaixo de 90% vale ``NA``.
"""

from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from datetime import timedelta
from typing import Protocol

from revarq.application.funnel_v13.evidence import PairInputs, StructuralMeasures
from revarq.domain.errors import PermanentError
from revarq.domain.funnel.criteria import (
    ExtractionCoverage,
    evaluate_a1,
    evaluate_a3,
    evaluate_s1,
    evaluate_s2,
)
from revarq.domain.funnel.states import CriterionState, Rq
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind
from revarq.domain.models.snapshot_extraction import SnapshotExtraction
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.file_classification import classify_file
from revarq.domain.rules.snapshot_graph_builder import build_snapshot_graph
from revarq.domain.study.calendar import STUDY_CALENDAR, StudyCalendar
from revarq.domain.study.reviews import is_human_author, split_reviews
from revarq.domain.study.windows import reviewed_by_window, snapshot_usable, valid_pairs_from
from revarq.ports.frozen_layout_builder import FrozenLayoutBuilder
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.snapshot_extractor import SnapshotExtractor
from revarq.ports.snapshot_source import WindowCommitSource

__all__ = ["IntermediateSnapshots", "PairCompleter"]

_STRICTLY_BEFORE = timedelta(seconds=1)
_GRAPH_WINDOW = 1  # o grafo do snapshot exige uma janela; aqui ela não é usada
NO_FINAL_COMMIT = "no commit on the default branch before the end of the observation window"


class PairCompleter(Protocol):
    """O que o funil usa dos 14 snapshots; os testes de composição trocam por um que não clona."""

    def complete(
        self,
        repo: RepoId,
        language: Language,
        measures: StructuralMeasures,
        pull_requests: Sequence[PullRequest],
    ) -> StructuralMeasures: ...


class IntermediateSnapshots:
    """Completa as medidas estruturais com ``valid_pairs`` e os insumos que o geraram."""

    def __init__(  # noqa: PLR0913 - cada porta é uma dependência distinta
        self,
        *,
        commits: WindowCommitSource,
        checkout: RepositoryCheckout,
        layouts: Callable[[Language], FrozenLayoutBuilder],
        extractors: Callable[[Language], SnapshotExtractor],
        thresholds: FunnelV13Thresholds,
        bots: BotDetector,
        ai_agents: AiAgentDetector,
        calendar: StudyCalendar = STUDY_CALENDAR,
    ) -> None:
        self._commits = commits
        self._checkout = checkout
        self._layouts = layouts
        self._extractors = extractors
        self._thresholds = thresholds
        self._bots = bots
        self._ai_agents = ai_agents
        self._calendar = calendar

    def complete(
        self,
        repo: RepoId,
        language: Language,
        measures: StructuralMeasures,
        pull_requests: Sequence[PullRequest],
    ) -> StructuralMeasures:
        """``measures`` com ``valid_pairs``, ou sem alteração se o A2 não pode mudar a decisão.

        Falha permanente (clone, checkout ou extrator) vira ``pair_failure``: o A2 é ``FALHA``
        e o repositório é reavaliado no passe final; nunca ``REPROVA``.
        """
        if not self._worth_measuring(measures, pull_requests):
            return measures
        reviewed = self._reviewed(language, pull_requests)
        try:
            edges = self._edges(repo, language)
        except PermanentError as error:
            return replace(measures, pair_failure=str(error))
        pairs = valid_pairs_from(reviewed, edges, self._thresholds.n_min, self._calendar)
        return replace(measures, valid_pairs=len(pairs), pairs=PairInputs(reviewed, edges))

    def _worth_measuring(
        self, measures: StructuralMeasures, pull_requests: Sequence[PullRequest]
    ) -> bool:
        """Só mede quem passa na RQ4 em tudo o que já se sabe: A1, A3, S1 e S2."""
        thresholds = self._thresholds
        if measures.failure is not None or measures.production_files in (None, 0):
            return False
        total = len(pull_requests)
        readable = sum(not pr.truncated for pr in pull_requests)
        humans = sum(
            is_human_author(pr, self._bots, self._ai_agents)
            and pr.merged_at is not None
            and self._calendar.is_observable(pr.merged_at)
            for pr in pull_requests
        )
        coverage = ExtractionCoverage(
            measures.production_files,
            measures.parsed_files,
            measures.edges,
            measures.unresolved_edges,
        )
        outcomes = (
            evaluate_a1(Rq.RQ4, humans, thresholds),
            evaluate_a3(readable, total, thresholds),
            evaluate_s1(Rq.RQ4, measures.modules, measures.cross_edges, thresholds),
            evaluate_s2(coverage, thresholds),
        )
        return all(outcome.state is CriterionState.PASSA for outcome in outcomes)

    def _reviewed(
        self, language: Language, pull_requests: Sequence[PullRequest]
    ) -> tuple[int, ...]:
        """PRs revisados por janela, na mesma população que dá ``x_k`` nas métricas: autor humano e
        ao menos um arquivo de produção (a mesma classificação gravada em ``pr_arquivos``)."""
        cutoff = self._calendar.cutoff
        flags = [
            (pr.merged_at, bool(split_reviews(pr, self._bots, self._ai_agents, cutoff).valid))
            for pr in pull_requests
            if pr.merged_at is not None
            and is_human_author(pr, self._bots, self._ai_agents)
            and self._calendar.is_observable(pr.merged_at)
            and any(classify_file(file.path, language).is_production for file in pr.files)
        ]
        return reviewed_by_window(flags, self._calendar)

    def _edges(self, repo: RepoId, language: Language) -> tuple[int | None, ...]:
        """``E_0`` a ``E_13``, com o layout congelado do snapshot final aplicado por caminho."""
        calendar = self._calendar
        final = self._commits.last_commit_until(repo, calendar.cutoff - _STRICTLY_BEFORE)
        if final is None:
            raise PermanentError(f"{repo.value}: {NO_FINAL_COMMIT}")
        root = self._checkout.checkout(repo, final.sha)
        layout = self._layouts(language).build(root, self._checkout.tracked_files(root))
        extractor = self._extractors(language)
        by_sha: dict[Sha, int | None] = {}
        edges: list[int | None] = []
        for index in range(calendar.count + 1):
            moment = calendar.snapshot_moment(index) - _STRICTLY_BEFORE
            point = self._commits.last_commit_until(repo, moment)
            if point is None:  # o repositório é mais novo que o snapshot: NA, não falha
                edges.append(None)
                continue
            if point.sha not in by_sha:
                by_sha[point.sha] = self._between_edges(repo, point.sha, layout, extractor)
            edges.append(by_sha[point.sha])
        return tuple(edges)

    def _between_edges(
        self, repo: RepoId, sha: Sha, layout: FrozenLayout, extractor: SnapshotExtractor
    ) -> int | None:
        root = self._checkout.checkout(repo, sha)
        files = self._checkout.tracked_files(root)
        extraction = extractor.extract(root, files)
        production = sum(layout.module_of(path) is not None for path in files)
        parsed = production - _unparsed(extraction, files, layout)
        if not snapshot_usable(production, parsed, self._thresholds.min_parsed_ratio):
            return None
        graph = build_snapshot_graph(repo, _GRAPH_WINDOW, extraction, files, layout)
        return sum(edge.kind is SnapshotEdgeKind.BETWEEN for edge in graph.edges)


def _unparsed(extraction: SnapshotExtraction, files: Collection[str], layout: FrozenLayout) -> int:
    tracked = frozenset(files)
    return sum(
        path in tracked and layout.module_of(path) is not None for path in extraction.unparsed
    )
