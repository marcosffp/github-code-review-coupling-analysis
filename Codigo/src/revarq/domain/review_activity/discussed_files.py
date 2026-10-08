"""``arquivos_discutidos``: arquivos de produção do PR com comentário inline humano."""

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.review_activity.authorship import is_pr_author
from revarq.domain.review_activity.production_files import production_paths
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["count_discussed_files"]


def count_discussed_files(
    pr: PullRequest, bots: BotDetector, classifier: ProductionFileClassifier
) -> int:
    """Caminhos distintos comentados por humanos que também são arquivos de produção do PR.

    Decisão: comentários inline do próprio autor do PR (login comparado sem diferenciar
    maiúsculas, como em ``n_revisores``), de bots e de contas ghost são ignorados, assim como
    caminhos fora dos arquivos de produção alterados (o AR tem o mesmo denominador do DR).
    """
    changed = production_paths(pr, classifier)
    commented = {
        comment.path
        for comment in pr.review_comments
        if bots.is_human(comment.author) and not is_pr_author(pr.author, comment.author)
    }
    return len(commented & changed)
