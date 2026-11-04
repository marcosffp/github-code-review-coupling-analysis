"""Os quatro fatores da atividade de revisão de um PR (v1.3, 6.3).

São ``c_pr``, ``i_pr``, ``a_pr`` e ``n_pr``.

Todos usam a mesma noção de pessoa e de review da seção 6.2: humano é quem não é bot, agente de IA
nem ``ghost``, e o autor do PR nunca revisa o próprio PR. Só vale o que aconteceu até o merge e
antes do corte *as-of*.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.review import Review
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.study.reviews import is_other_human, split_reviews

__all__ = ["PrActivity", "pr_activity"]

_ONE_DAY = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class PrActivity:
    """Fatores de um PR mesclado com pelo menos um arquivo de produção.

    ``comments_per_file`` é ``c_pr``; ``iteration_rate`` é ``i_pr``; ``coverage`` é ``a_pr``;
    ``reviewers`` é ``n_pr``. ``valid_reviews`` e ``reviewed`` ficam à parte porque a janela
    exige PRs *revisados* (RQ4), e um PR sem review válido ainda tem os quatro fatores (com
    ``i_pr``, ``a_pr`` e ``n_pr`` iguais a 0).
    """

    number: int
    production_files: int
    comments_per_file: float
    iteration_rate: float
    coverage: float
    reviewers: int
    valid_reviews: int

    @property
    def reviewed(self) -> bool:
        return self.valid_reviews > 0


def pr_activity(
    pr: PullRequest,
    production_paths: Collection[str],
    bots: BotDetector,
    ai_agents: AiAgentDetector,
    cutoff: datetime,
) -> PrActivity | None:
    """Os fatores do PR, ou ``None`` se ele não é da população (não mesclado ou sem produção).

    ``production_paths`` são os caminhos (do PR) que são arquivo de produção; o PR é medido sobre
    eles, não sobre todos os arquivos alterados.

    - ``c_pr``: comentários humanos que não são do autor (inline, corpo de review válido e
      conversa), até o merge, ÷ nº de arquivos de produção alterados.
    - ``i_pr``: commits depois do primeiro review válido ÷ max(dias abertos, 1); 0 sem review.
    - ``a_pr``: arquivos de produção com comentário inline humano ÷ arquivos de produção.
    - ``n_pr``: revisores humanos distintos nos reviews válidos.
    """
    merged = pr.merged_at
    changed = {file.path: file for file in pr.files if file.path in production_paths}
    if merged is None or not changed:
        return None
    split = split_reviews(pr, bots, ai_agents, cutoff)
    valid = split.valid
    inline = [
        comment
        for comment in pr.review_comments
        if is_other_human(comment.author, pr, bots, ai_agents)
        and comment.created_at <= merged
        and comment.created_at < cutoff
    ]
    conversation = [
        comment
        for comment in pr.conversation_comments
        if is_other_human(comment.author, pr, bots, ai_agents)
        and comment.created_at <= merged
        and comment.created_at < cutoff
    ]
    comments = len(inline) + len(conversation) + sum(1 for review in valid if review.has_text)
    commented_paths = {comment.path for comment in inline}
    discussed = sum(
        1
        for file in changed.values()
        if file.path in commented_paths or file.previous_path in commented_paths
    )
    return PrActivity(
        number=pr.number,
        production_files=len(changed),
        comments_per_file=comments / len(changed),
        iteration_rate=_iteration_rate(pr, valid, merged),
        coverage=discussed / len(changed),
        reviewers=len({_login(review) for review in valid}),
        valid_reviews=len(valid),
    )


def _login(review: Review) -> str:
    assert review.author is not None  # um review válido sempre tem autor humano
    return review.author.login.lower()


def _iteration_rate(pr: PullRequest, valid: tuple[Review, ...], merged: datetime) -> float:
    if not valid:
        return 0.0
    first = min(review.submitted_at for review in valid)
    after = sum(1 for commit in pr.commits if commit.committed_at > first)
    open_days = max((merged - pr.created_at) / _ONE_DAY, 1.0)
    return after / open_days
