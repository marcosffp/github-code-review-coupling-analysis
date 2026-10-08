"""Regra: o gate da extração local ao diff passa (G2, G5 e G6 do protocolo)."""

from typing import Final

from revarq.domain.models.diff_local_record import DiffLocalRecord
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.diff_local_summary import (
    LanguageSummary,
    RepositorySummary,
    language_summaries,
    repository_summaries,
)
from revarq.domain.validation.violation import Violation

__all__ = ["MIN_FILE_LIST_AGREEMENT", "DiffLocalGate"]

MIN_FILE_LIST_AGREEMENT: Final = 0.9
_FILE: Final = "diff_local.csv"


class DiffLocalGate:
    """Confere o ``diff_local_Pn`` quando ele existe; sem linhas, não há o que conferir.

    Três reprovações (as linhas ``falha`` não entram nas médias):

    - a concordância média das arestas de uma linguagem fica abaixo de
      ``[study] diff_local_min_agreement`` (G6), ou nenhum PR da linguagem foi medido;
    - um PR tem aresta que a extração completa viu mudar com a origem fora dos arquivos do PR
      (G5, a falha do Java no piloto), uma violação por PR, mesmo com concordância total;
    - num repositório, a lista do ``git diff --name-only pai merge`` coincide com a lista de
      arquivos do PR em menos de 90% dos PRs sorteados (G2, 5.4). O 90% é fixo pelo protocolo.
    """

    code = "diff_local_gate"

    def __init__(self, minimum_agreement: float = 0.95) -> None:
        self._minimum = minimum_agreement

    def check(self, dataset: ContractDataset) -> list[Violation]:
        rows = dataset.diff_local
        found = [
            *self._agreement_violations(language_summaries(rows)),
            *self._outside_violations(rows),
            *self._file_list_violations(repository_summaries(rows)),
        ]
        return sorted(found, key=lambda violation: (violation.key, violation.message))

    def _agreement_violations(self, summaries: list[LanguageSummary]) -> list[Violation]:
        found: list[Violation] = []
        for summary in summaries:
            mean = summary.mean_agreement
            language = summary.language.value
            if mean is None:
                message = f"no pull request of {language} was measured ({summary.failed} failed)"
            elif mean < self._minimum:
                message = (
                    f"mean agreement {mean:.3f} over {summary.measured} pull requests is below "
                    f"the minimum {self._minimum}"
                )
            else:
                continue
            found.append(Violation(self.code, _FILE, language, message))
        return found

    def _outside_violations(self, rows: tuple[DiffLocalRecord, ...]) -> list[Violation]:
        return [
            Violation(
                self.code,
                _FILE,
                f"{row.repo_id.value}#{row.pr_id}",
                f"{row.outside_diff_edges} edges changed by the pull request have a source "
                "outside its changed files",
            )
            for row in rows
            if row.outside_diff_edges
        ]

    def _file_list_violations(self, summaries: list[RepositorySummary]) -> list[Violation]:
        return [
            Violation(
                self.code,
                _FILE,
                summary.repo_id.value,
                f"the git diff file list equals the pull request file list in "
                f"{summary.list_matches}/{summary.measured} sampled pull requests "
                f"({agreement:.3f}), below {MIN_FILE_LIST_AGREEMENT}",
            )
            for summary in summaries
            if (agreement := summary.list_agreement) is not None
            and agreement < MIN_FILE_LIST_AGREEMENT
        ]
