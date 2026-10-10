"""Cálculo das contagens do funil a partir dos PRs integrados na janela de estudo."""

from collections import Counter
from collections.abc import Sequence
from statistics import median

from revarq.domain.criteria.funnel_measures import FunnelMeasures
from revarq.domain.models.account import Account
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.rules.merge_method import MergeMethod, infer_merge_method

__all__ = ["measure_funnel"]


def measure_funnel(  # noqa: PLR0913, PLR0917 - cada insumo é uma entrada distinta do funil
    prs: Sequence[PullRequest],
    grid: FixedWindowGrid,
    bots: BotDetector,
    ai_agents: AiAgentDetector,
    commits: CommitCounts,
    low_window_prs: int,
) -> FunnelMeasures:
    """Conta os PRs integrados dentro da grade; os de fora dela são ignorados.

    Um PR de bot ou de agente de IA não entra nas razões de revisão (a população delas são os
    PRs de autor humano). Um PR é revisado se um humano diferente do autor fez review ou
    comentou (review, comentário inline ou de conversa).
    """
    inside = [pr for pr in prs if pr.merged_at is not None and grid.window_of(pr.merged_at)]
    automated = [pr for pr in inside if _is_automated(pr.author, bots, ai_agents)]
    humans = [pr for pr in inside if not _is_automated(pr.author, bots, ai_agents)]
    reviewed = [pr for pr in humans if _is_reviewed(pr, bots)]
    methods = Counter(_method_of(pr) for pr in inside)
    per_window = _reviewed_per_window(reviewed, grid)
    return FunnelMeasures(
        merged_prs=len(inside),
        human_authored_prs=len(humans),
        human_reviewed_prs=len(reviewed),
        bot_prs=len(automated),
        commits_total=commits.total,
        commits_without_pr=commits.without_pull_request,
        inline_commented_prs=sum(_has_inline_comment(pr, bots) for pr in reviewed),
        merge_count=methods[MergeMethod.MERGE],
        squash_count=methods[MergeMethod.SQUASH],
        unknown_count=len(inside) - methods[MergeMethod.MERGE] - methods[MergeMethod.SQUASH],
        median_reviewed_per_window=float(median(per_window)),
        low_windows=sum(count < low_window_prs for count in per_window),
        window_count=len(per_window),
    )


def _is_automated(author: Account | None, bots: BotDetector, ai_agents: AiAgentDetector) -> bool:
    return bots.is_bot(author) or ai_agents.is_ai_agent(author)


def _participants(pr: PullRequest) -> list[Account | None]:
    accounts = [review.author for review in pr.reviews]
    accounts += [comment.author for comment in pr.review_comments]
    accounts += [comment.author for comment in pr.conversation_comments]
    return accounts


def _is_other_human(who: Account | None, pr: PullRequest, bots: BotDetector) -> bool:
    if who is None or not bots.is_human(who):
        return False
    return pr.author is None or who.login.lower() != pr.author.login.lower()


def _is_reviewed(pr: PullRequest, bots: BotDetector) -> bool:
    return any(_is_other_human(who, pr, bots) for who in _participants(pr))


def _has_inline_comment(pr: PullRequest, bots: BotDetector) -> bool:
    return any(_is_other_human(comment.author, pr, bots) for comment in pr.review_comments)


def _method_of(pr: PullRequest) -> MergeMethod:
    commits = len(pr.commits) if pr.commit_count is None else pr.commit_count
    return infer_merge_method(len(pr.parent_shas), commits, pr.merge_commit_subject, pr.number)


def _reviewed_per_window(reviewed: Sequence[PullRequest], grid: FixedWindowGrid) -> list[int]:
    counts = Counter(grid.window_of(pr.merged_at) for pr in reviewed if pr.merged_at is not None)
    return [counts[window] for window in grid.windows()]
