"""Regra: pelo menos um arquivo de produção alterado (1.4 passo 4)."""

from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["TouchesProductionCode"]


class TouchesProductionCode:
    reason = "no_production_code"

    def __init__(self, production: ProductionFileClassifier) -> None:
        self._production = production

    def accepts(self, pr: PullRequest) -> bool:
        return any(self._production.is_production(file.path) for file in pr.files)
