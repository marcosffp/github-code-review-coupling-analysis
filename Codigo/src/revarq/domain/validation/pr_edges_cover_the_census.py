"""Regra: todo PR da grade fixa com arquivo de produção tem a sua linha de ``pr_arestas``."""

from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["PrEdgesCoverTheCensus"]

_FILE = "pr_arestas.csv"


class PrEdgesCoverTheCensus:
    """O censo e as respostas por PR andam juntos (protocolo 7.9).

    Todo PR com ``janela_fixa`` e ao menos um arquivo de produção em ``pr_arquivos`` precisa de
    uma linha em ``pr_arestas``, de qualquer ``status`` (uma ``falha`` registrada é uma linha;
    o que a regra pega é o PR que nunca foi processado). Uma linha de PR que não está em
    ``pr_dados`` também é violação.
    """

    code = "pr_edges_cover_the_census"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        covered = {(row.repo_id, row.pr_id) for row in dataset.pr_edges}
        known = {(pr.repo_id, pr.pr_id) for pr in dataset.pull_requests}
        producing = {(row.repo_id, row.pr_id) for row in dataset.files if row.is_production}
        needed = {
            (pr.repo_id, pr.pr_id)
            for pr in dataset.pull_requests
            if pr.fixed_window is not None and (pr.repo_id, pr.pr_id) in producing
        }
        missing = [(key, "pull request without a pr_arestas row") for key in needed - covered]
        orphans = [
            (key, "pr_arestas row of a pull request not in pr_dados") for key in covered - known
        ]
        return [
            Violation(self.code, _FILE, _label(repo, pr_id), message)
            for (repo, pr_id), message in sorted(
                [*missing, *orphans], key=lambda item: (item[0][0].value, item[0][1])
            )
        ]


def _label(repo: RepoId, pr_id: int) -> str:
    return f"{repo.value}#{pr_id}"
