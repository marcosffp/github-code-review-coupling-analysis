"""Regra: nenhum módulo "contêiner" engole outros módulos."""

from collections import defaultdict

from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["NoContainerModule"]


class NoContainerModule:
    """A raiz de um módulo não contém a raiz de outro (lição L20).

    A exceção é o módulo ``core``, que existe para ficar com o que os submódulos não possuem:
    o dono de cada arquivo continua único porque vence a raiz mais específica.
    """

    code = "no_container_module"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        by_repo: dict[RepoId, list[ModuleRecord]] = defaultdict(list)
        for module in dataset.modules:
            by_repo[module.repo_id].append(module)
        return [
            Violation(
                self.code,
                "modulos.csv",
                f"{repo.value}:{module.module}",
                f"module root {module.root!r} contains the root of another module",
            )
            for repo, modules in sorted(by_repo.items(), key=lambda item: item[0].value)
            for module in sorted(modules, key=lambda record: record.module)
            if not module.rule.is_catch_all and _contains_another(module, modules)
        ]


def _contains_another(module: ModuleRecord, modules: list[ModuleRecord]) -> bool:
    prefix = f"{module.root}/"
    return any(other.root.startswith(prefix) for other in modules)
