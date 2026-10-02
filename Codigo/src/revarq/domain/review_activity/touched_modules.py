"""``modulos_tocados``: módulos com pelo menos um arquivo de produção alterado."""

from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["touched_modules"]


def touched_modules(
    pr: PullRequest, layout: ModuleLayout, production: ProductionFileClassifier
) -> tuple[str, ...]:
    """Módulos ordenados e sem repetição; arquivos de teste ou fora de módulos são ignorados."""
    paths = [file.path for file in pr.files if production.is_production(file.path)]
    modules = {layout.module_of(path) for path in paths}
    return tuple(sorted(module for module in modules if module is not None))
