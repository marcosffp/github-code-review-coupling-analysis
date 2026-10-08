"""Montagem da linha de ``pr_dados_Pn.csv`` a partir de um PR e de suas métricas diretas."""

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_record import GHOST_LOGIN, PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.review_activity.review_activity import ReviewActivity
from revarq.domain.review_activity.touched_modules import touched_modules
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["build_pull_request_record"]


def build_pull_request_record(  # noqa: PLR0913, PLR0917 - um argumento por informação do registro
    pr: PullRequest,
    repo: RepoId,
    member: Member,
    window: WindowIndex,
    activity: ReviewActivity,
    pr_type: PullRequestType,
    layout: ModuleLayout,
    classifier: ProductionFileClassifier,
    in_delta_sample: bool,
    *,
    bots: BotDetector,
    ai_agents: AiAgentDetector,
) -> PullRequestRecord:
    """Monta o registro; ``layout`` é o da release que fecha a janela do PR.

    Um PR sem data de integração ou sem os SHAs de merge e de pai é dado ruim do repositório.
    Autor bot, agente de IA ou conta removida (``ghost``) é marcado, nunca descartado.
    """
    if pr.merged_at is None or pr.merge_commit_sha is None or pr.parent_sha is None:
        raise ContractViolation(f"PR {pr.number}: merged_at and merge shas are required")
    modules = touched_modules(pr, layout, classifier)
    return PullRequestRecord(
        repo_id=repo,
        pr_id=pr.number,
        member=member,
        window=window,
        created_at=pr.created_at,
        merged_at=pr.merged_at,
        merge_commit_sha=pr.merge_commit_sha,
        parent_sha=pr.parent_sha,
        author_login=GHOST_LOGIN if pr.author is None else pr.author.login,
        author_is_bot=bots.is_bot(pr.author),
        author_is_ai_agent=ai_agents.is_ai_agent(pr.author),
        reviewer_count=activity.reviewer_count,
        had_human_review=activity.reviewer_count >= 1,
        comment_count=activity.comment_count,
        iteration_count=activity.iteration_count,
        merge_time_hours=activity.merge_time_hours,
        changed_files=activity.changed_files,
        production_files=activity.production_files,
        discussed_files=activity.discussed_files,
        changed_lines=activity.changed_lines,
        pr_type=pr_type,
        touched_modules=modules,
        touched_module_count=len(modules),
        total_modules=len(layout.modules),
        in_delta_sample=in_delta_sample,
    )
