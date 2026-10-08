"""Montagem da linha de ``pr_dados_Pn.csv`` a partir de um PR e de suas métricas diretas."""

from revarq.domain.errors import ContractViolation
from revarq.domain.models.member import Member
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_record import GHOST_LOGIN, PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.review_activity.first_review import first_review_at
from revarq.domain.review_activity.review_activity import ReviewActivity
from revarq.domain.review_activity.touched_modules import touched_modules
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.merge_method import cited_pull_request_number, infer_merge_method
from revarq.domain.rules.production_files import ProductionFileClassifier
from revarq.domain.rules.pull_request_shape import LARGE_PULL_REQUEST_FILES, is_large, is_stacked

__all__ = ["build_pull_request_record"]


def build_pull_request_record(  # noqa: PLR0913, PLR0917 - um argumento por informação do registro
    pr: PullRequest,
    repo: RepoId,
    member: Member,
    window: WindowIndex | None,
    activity: ReviewActivity,
    pr_type: PullRequestType,
    layout: ModuleLayout,
    classifier: ProductionFileClassifier,
    in_delta_sample: bool,
    *,
    bots: BotDetector,
    ai_agents: AiAgentDetector,
    default_branch: str,
    fixed_window: int | None = None,
    large_threshold: int = LARGE_PULL_REQUEST_FILES,
) -> PullRequestRecord:
    """Monta o registro; ``layout`` é o da release que fecha a janela do PR.

    ``window`` é vazia para o PR que só pertence à grade fixa, e ``fixed_window`` vazia para o que
    só pertence às releases; ``large_threshold`` vem de ``[study] large_pr_files``.

    Um PR sem data de integração ou sem os SHAs de merge e de pai é dado ruim do repositório.
    Autor bot, agente de IA ou conta removida (``ghost``) é marcado, nunca descartado.

    Os campos do protocolo 7.2 que o GitHub não informou (contagens, autor do merge) ficam
    vazios, nunca inventados. ``cria_ou_remove_modulo`` fica vazio até o Plano 10.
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
        title=pr.title,
        labels=pr.labels,
        author_association=pr.author_association,
        ready_for_review_at=pr.ready_for_review_at,
        first_review_at=first_review_at(pr, bots),
        merged_by=pr.merged_by,
        merge_parents=pr.parent_shas,
        merge_method=infer_merge_method(
            len(pr.parent_shas),
            _commits_of(pr),
            pr.merge_commit_subject,
            pr.number,
        ),
        base_ref=pr.base_branch,
        additions=pr.additions,
        deletions=pr.deletions,
        total_changed_files=pr.changed_files,
        commit_count=pr.commit_count,
        truncated=pr.truncated,
        stacked=is_stacked(pr.base_branch, default_branch),
        large=is_large(_files_of(pr), large_threshold),
        merge_subject_pr_number=cited_pull_request_number(pr.merge_commit_subject),
        creates_or_removes_module=None,
        fixed_window=fixed_window,
    )


def _commits_of(pr: PullRequest) -> int:
    return len(pr.commits) if pr.commit_count is None else pr.commit_count


def _files_of(pr: PullRequest) -> int:
    return len(pr.files) if pr.changed_files is None else pr.changed_files
