"""Evidências do funil de um candidato obtidas do GitHub, de forma preguiçosa e memoizada."""

from collections.abc import Collection
from datetime import datetime
from functools import cached_property

from revarq.application.selection.funnel_measurement import measure_pull_requests
from revarq.application.selection.structure_measurer import StructureMeasurer
from revarq.domain.criteria.funnel_measures import PrMeasures
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.measures_record import MeasuresRecord
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.ports.candidate_prefetch import PrefetchedCandidate
from revarq.ports.clock import Clock
from revarq.ports.commit_activity import CommitActivitySource
from revarq.ports.merged_count import MergedCountSource
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.repository_info import RepositoryInfoSource

__all__ = ["GitHubFunnelEvidence"]


class GitHubFunnelEvidence:
    """Implementa ``FunnelEvidence``: cada fonte é consultada no máximo uma vez, e só quando um
    critério pede o dado (``preloaded`` traz do lote os metadados e a contagem da janela, que
    seguem memoizados e só contam quando pedidos; ``cached`` traz as medidas de uma execução
    anterior, usadas sem chamar a API), do mais barato ao mais caro: metadados,
    contagem da janela, PRs (as medidas de volume, revisão, bots, comentário inline e merge saem
    todas deles), commits e estrutura. Um candidato reprovado nos metadados nunca baixa os PRs;
    um reprovado só com os PRs nunca varre os commits.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - cada fonte e regra é uma dependência distinta
        self,
        repo: RepoId,
        info: RepositoryInfoSource,
        counts: MergedCountSource,
        pull_requests: PullRequestSource,
        commits: CommitActivitySource,
        clock: Clock,
        *,
        grid: FixedWindowGrid,
        bots: BotDetector,
        ai_agents: AiAgentDetector,
        excluded: Collection[RepoId],
        low_window_prs: int,
        structure: StructureMeasurer,
        preloaded: PrefetchedCandidate | None = None,
        cached: MeasuresRecord | None = None,
    ) -> None:
        self._repo = repo
        self._info = info
        self._counts = counts
        self._pull_requests = pull_requests
        self._commits = commits
        self._clock = clock
        self._grid = grid
        self._bots = bots
        self._ai_agents = ai_agents
        self._excluded = frozenset(excluded)
        self._low_window_prs = low_window_prs
        self._structure = structure
        self._preloaded = preloaded
        self._cached = cached

    def metadata(self) -> RepositoryMetadata:
        return self._metadata

    def now(self) -> datetime:
        return self._now

    def is_excluded(self) -> bool:
        return self._repo in self._excluded

    def window_pr_count(self) -> int:
        return self._window_pr_count

    def pr_measures(self) -> PrMeasures:
        return self._pr_measures

    def commit_counts(self) -> CommitCounts:
        return self._commit_counts

    def structure(self) -> StructureAssessment:
        return self._structure_assessment

    def computed_window_pr_count(self) -> int | None:
        """A contagem barata, se algum critério já a pediu; nunca faz chamadas."""
        return self.__dict__.get("_window_pr_count")

    def computed_pr_measures(self) -> PrMeasures | None:
        """As contagens dos PRs, se algum critério já as pediu; nunca faz chamadas."""
        return self.__dict__.get("_pr_measures")

    def computed_commit_counts(self) -> CommitCounts | None:
        """As contagens de commits, se o critério R3 já as pediu; nunca faz chamadas."""
        return self.__dict__.get("_commit_counts")

    def computed_structure(self) -> StructureAssessment | None:
        """A avaliação estrutural, se algum critério já a pediu; nunca clona."""
        return self.__dict__.get("_structure_assessment")

    @cached_property
    def _metadata(self) -> RepositoryMetadata:
        loaded = self._preloaded
        if loaded is not None:
            if loaded.error is not None:
                raise loaded.error
            if loaded.metadata is not None:
                return loaded.metadata
        return self._info.metadata(self._repo)

    @cached_property
    def _now(self) -> datetime:
        return self._clock.now()

    @cached_property
    def _window_pr_count(self) -> int:
        if self._cached is not None and self._cached.window_prs is not None:
            return self._cached.window_prs
        loaded = self._preloaded
        if loaded is not None and loaded.window_pr_count is not None:
            return loaded.window_pr_count
        start, end = self._grid.span()
        return self._counts.merged_count_between(self._repo, start, end)

    @cached_property
    def _prs(self) -> tuple[PullRequest, ...]:
        start, end = self._grid.span()
        branch = self._metadata.default_branch
        return self._pull_requests.merged_between(self._repo, branch, start, end)

    @cached_property
    def _pr_measures(self) -> PrMeasures:
        if self._cached is not None and (kept := self._cached.pr_measures()) is not None:
            return kept
        return measure_pull_requests(
            self._prs, self._grid, self._bots, self._ai_agents, self._low_window_prs
        )

    @cached_property
    def _commit_counts(self) -> CommitCounts:
        if self._cached is not None and (kept := self._cached.commit_counts()) is not None:
            return kept
        start, end = self._grid.span()
        return self._commits.commit_counts(self._repo, start, end)

    @cached_property
    def _structure_assessment(self) -> StructureAssessment:
        return self._structure.measure(self._prs)
