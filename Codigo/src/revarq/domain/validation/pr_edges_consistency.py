"""Regra: as respostas de ``pr_arestas`` são coerentes entre si e com os dados do PR."""

from collections import Counter

from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["PrEdgesConsistency"]

_FILE = "pr_arestas.csv"
_TOLERANCE = 1e-4  # os valores por arquivo têm 4 casas decimais
_RESPONSES = ("churn_total", "churn_entre", "churn_intra", "delta_fronteira")


class PrEdgesConsistency:
    """Confere cada linha ``ok``: ``churn_total = churn_entre + churn_intra``, ``|delta_fronteira|
    <= churn_entre``, versões por arquivo = resposta / ``n_arquivos_producao``, a contagem de
    arquivos de produção contra ``pr_arquivos``, e ``cria_ou_remove_modulo`` e ``pr_grande``
    contra ``pr_dados`` (a marca de ``pr_dados`` ainda vazia não conta como divergência).
    Uma linha ``sem_arquivos_de_producao`` não pode ter arquivo de produção em ``pr_arquivos``.
    """

    code = "pr_edges_consistency"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        pull_requests = {(pr.repo_id, pr.pr_id): pr for pr in dataset.pull_requests}
        production = Counter((row.repo_id, row.pr_id) for row in dataset.files if row.is_production)
        has_files = {(row.repo_id, row.pr_id) for row in dataset.files}
        violations: list[Violation] = []
        for row in sorted(dataset.pr_edges, key=lambda r: (r.repo_id.value, r.pr_id)):
            key = (row.repo_id, row.pr_id)
            messages = _messages(row, pull_requests.get(key), production[key], key in has_files)
            label = f"{row.repo_id.value}#{row.pr_id}"
            violations += [Violation(self.code, _FILE, label, message) for message in messages]
        return violations


def _messages(
    row: PullRequestEdgeRecord, pr: PullRequestRecord | None, files: int, has_files: bool
) -> list[str]:
    if row.status is PrEdgeStatus.FAILURE:
        return []
    messages = _file_count_messages(row, files, has_files)
    if row.status is PrEdgeStatus.OK:
        messages += _response_messages(row)
    if pr is not None:
        messages += _pr_dados_messages(row, pr)
    return messages


def _file_count_messages(row: PullRequestEdgeRecord, files: int, has_files: bool) -> list[str]:
    if not has_files:
        return []
    if row.status is PrEdgeStatus.NO_PRODUCTION_FILES and files:
        return [f"status is {row.status.value} but pr_arquivos has {files} production file(s)"]
    if row.status is PrEdgeStatus.OK and row.production_files != files:
        counted = f"n_arquivos_producao is {row.production_files}"
        return [f"{counted} but pr_arquivos has {files} production file(s)"]
    return []


def _response_messages(row: PullRequestEdgeRecord) -> list[str]:
    counts = [value for value in row.counts if value is not None]
    per_file = [value for value in row.per_file if value is not None]
    if len(counts) != len(_RESPONSES) or len(per_file) != len(_RESPONSES):
        return []
    total, between, within, delta = counts
    messages: list[str] = []
    if total != between + within:
        messages.append(
            f"churn_total is {total} but churn_entre + churn_intra is {between + within}"
        )
    if abs(delta) > between:
        messages.append(f"delta_fronteira {abs(delta)} exceeds churn_entre {between}")
    for name, value, shown in zip(_RESPONSES, counts, per_file, strict=True):
        expected = round(value / row.production_files, 4)
        if abs(shown - expected) > _TOLERANCE:
            messages.append(
                f"{name}_por_arquivo is {shown} but {name} / n_arquivos_producao is {expected}"
            )
    return messages


def _pr_dados_messages(row: PullRequestEdgeRecord, pr: PullRequestRecord) -> list[str]:
    messages: list[str] = []
    mark = pr.creates_or_removes_module
    if (
        mark is not None
        and row.creates_or_removes_module is not None
        and mark != row.creates_or_removes_module
    ):
        messages.append(
            f"cria_ou_remove_modulo is {_flag(row.creates_or_removes_module)} "
            f"but pr_dados says {_flag(mark)}"
        )
    if row.large != pr.large:
        messages.append(f"pr_grande is {_flag(row.large)} but pr_dados says {_flag(pr.large)}")
    return messages


def _flag(value: bool) -> str:
    return "true" if value else "false"
