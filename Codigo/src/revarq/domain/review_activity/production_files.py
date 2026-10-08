"""``n_arquivos_producao``: arquivos alterados que são código de produção (protocolo 6.4)."""

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["count_production_files", "production_paths"]


def production_paths(pr: PullRequest, classifier: ProductionFileClassifier) -> frozenset[str]:
    return frozenset(file.path for file in pr.files if classifier.is_production(file.path))


def count_production_files(pr: PullRequest, classifier: ProductionFileClassifier) -> int:
    """Denominador do DR e do AR: arquivos de teste, documentação etc. não entram."""
    return len(production_paths(pr, classifier))
