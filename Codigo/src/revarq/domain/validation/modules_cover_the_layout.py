"""Regra: todo arquivo de produção do último snapshot tem um módulo dono."""

from collections import defaultdict

from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_summary_record import ModuleSummaryRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["ModulesCoverTheLayout"]

_SUMMARY_FILE = "modulos_resumo.csv"
_MODULES_FILE = "modulos.csv"


class ModulesCoverTheLayout:
    """O layout congelado cobre os arquivos de produção do escopo (protocolo 6.1, dono único).

    Para cada repositório com resumo: nenhum arquivo de produção sem dono, os arquivos dos
    módulos somam os de produção e o número de módulos confere com as linhas de ``modulos``.
    Módulos sem resumo também são violação.
    """

    code = "modules_cover_the_layout"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        by_repo: dict[RepoId, list[ModuleRecord]] = defaultdict(list)
        for module in dataset.modules:
            by_repo[module.repo_id].append(module)
        summarized = {summary.repo_id for summary in dataset.module_summaries}
        violations = [
            violation
            for summary in dataset.module_summaries
            for violation in self._check_summary(summary, by_repo.get(summary.repo_id, []))
        ]
        violations += [
            Violation(self.code, _MODULES_FILE, repo.value, "modules without a summary row")
            for repo in sorted(set(by_repo) - summarized, key=lambda repo: repo.value)
        ]
        return violations

    def _check_summary(
        self, summary: ModuleSummaryRecord, modules: list[ModuleRecord]
    ) -> list[Violation]:
        key = summary.repo_id.value
        problems: list[str] = []
        if summary.unowned_files:
            problems.append(f"{summary.unowned_files} production file(s) without a module")
        owned = sum(module.file_count for module in modules)
        if owned + summary.unowned_files != summary.production_files:
            problems.append(
                f"{owned} file(s) in the modules but {summary.production_files} production file(s)"
            )
        if summary.module_count != len(modules):
            problems.append(
                f"{summary.module_count} module(s) in the summary but {len(modules)} row(s)"
            )
        return [Violation(self.code, _SUMMARY_FILE, key, problem) for problem in problems]
