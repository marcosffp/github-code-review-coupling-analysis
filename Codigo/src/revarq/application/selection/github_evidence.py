"""Evidências de um repositório obtidas do GitHub, para os critérios C1 a C10."""

from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timedelta
from functools import cached_property

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.tag import Tag
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.review_activity.reviewers import human_reviewer_logins
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.domain.rules.window_assigner import WindowAssigner
from revarq.ports.clock import Clock
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.release_source import ReleaseSource
from revarq.ports.repository_info import RepositoryInfoSource

__all__ = ["GitHubEvidence"]

_TWENTY_FOUR_MONTHS = timedelta(days=730)
_NOT_AVAILABLE = "not available during selection"


class GitHubEvidence:
    """Implementa ``RepositoryEvidence`` para C1 a C10, de forma preguiçosa e memoizada.

    Cada fonte é consultada no máximo uma vez, e só quando um critério pede o dado. As razões
    (C7, C8, C10) usam os PRs integrados nas janelas, a mesma população do C6 e do C9. Como a
    busca do GitHub só devolve PRs integrados, todo PR das janelas tem ``merged_at`` e a razão
    do C10 é 1.0 por construção.
    """

    def __init__(  # noqa: PLR0913, PLR0917 - cada fonte e regra é uma dependência distinta
        self,
        repo: RepoId,
        info: RepositoryInfoSource,
        releases: ReleaseSource,
        pull_requests: PullRequestSource,
        clock: Clock,
        bots: BotDetector,
        tag_policy: StableTagPolicy,
        release_count: int,
        eligibility: PullRequestEligibility,
        thresholds: AcceptanceThresholds,
    ) -> None:
        self._repo = repo
        self._info = info
        self._releases = releases
        self._pull_requests = pull_requests
        self._clock = clock
        self._bots = bots
        self._tag_policy = tag_policy
        self._release_count = release_count
        self._eligibility = eligibility
        # Mantido por contrato da fábrica (todas as evidências recebem os limiares). Hoje as
        # janelas vêm de ``release_count`` e nenhum método compara contra um limiar.
        self._thresholds = thresholds

    def metadata(self) -> RepositoryMetadata:
        return self._metadata

    def now(self) -> datetime:
        return self._now

    def stable_release_count(self) -> int:
        """Tags estáveis distintas por commit."""
        stable = (tag for tag in self._tags if self._tag_policy.is_stable(tag.name))
        return len({tag.commit_sha for tag in stable})

    def merged_prs_last_24_months(self) -> int:
        return self._merged_last_24_months

    def distinct_human_reviewers(self) -> int:
        """Humanos distintos, fora o autor, com review ou comentário de revisão nas janelas."""
        logins: set[str] = set()
        for pr in self._window_prs:
            logins |= human_reviewer_logins(pr, self._bots)
        return len(logins)

    def reviewed_ratio(self) -> float:
        """PRs com review, comentário de revisão ou de conversa de humano não autor."""
        return self._ratio(sum(self._has_human_discussion(pr) for pr in self._window_prs))

    def bot_ratio(self) -> float:
        return self._ratio(sum(self._bots.is_bot(pr.author) for pr in self._window_prs))

    def eligible_prs_per_window(self) -> Mapping[WindowIndex, int]:
        """Elegíveis de cada janela; as janelas sem nenhum aparecem com 0."""
        return self._eligible_per_window

    def merged_at_ratio(self) -> float:
        return self._ratio(sum(pr.merged_at is not None for pr in self._window_prs))

    def module_count(self) -> int:
        raise ContractViolation(_NOT_AVAILABLE)

    def extractor_succeeds(self) -> bool:
        raise ContractViolation(_NOT_AVAILABLE)

    @cached_property
    def _metadata(self) -> RepositoryMetadata:
        return self._info.metadata(self._repo)

    @cached_property
    def _now(self) -> datetime:
        return self._clock.now()

    @cached_property
    def _merged_last_24_months(self) -> int:
        return self._info.merged_pull_request_count(self._repo, self._now - _TWENTY_FOUR_MONTHS)

    @cached_property
    def _tags(self) -> tuple[Tag, ...]:
        return self._releases.tags(self._repo)

    @cached_property
    def _selected_releases(self) -> tuple[ReleaseRecord, ...]:
        selector = ReleaseSelector(self._tag_policy, self._release_count)
        selected = selector.select(self._repo, self._tags)
        if len(selected) < self._release_count:
            raise ContractViolation(
                f"{self._repo} has {len(selected)} stable releases, "
                f"{self._release_count} are needed to form windows"
            )
        return selected

    @cached_property
    def _assigner(self) -> WindowAssigner:
        return WindowAssigner(self._selected_releases)

    @cached_property
    def _window_prs(self) -> tuple[PullRequest, ...]:
        first, last = self._selected_releases[0], self._selected_releases[-1]
        branch = self._metadata.default_branch
        return self._pull_requests.merged_between(
            self._repo, branch, first.release_date, last.release_date
        )

    @cached_property
    def _eligible_per_window(self) -> Mapping[WindowIndex, int]:
        counts = Counter(
            self._assigner.window_of(pr.merged_at)
            for pr in self._window_prs
            if pr.merged_at is not None and self._eligibility.is_eligible(pr)
        )
        return {window: counts[window] for window in self._assigner.windows}

    def _ratio(self, count: int) -> float:
        total = len(self._window_prs)
        return count / total if total else 0.0

    def _has_human_discussion(self, pr: PullRequest) -> bool:
        participants = [review.author for review in pr.reviews]
        participants += [comment.author for comment in pr.review_comments]
        participants += [comment.author for comment in pr.conversation_comments]
        return any(self._is_human_other_than_author(who, pr.author) for who in participants)

    def _is_human_other_than_author(self, who: Account | None, author: Account | None) -> bool:
        if who is None or not self._bots.is_human(who):
            return False
        return author is None or who.login.lower() != author.login.lower()
