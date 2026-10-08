"""Conferências das tabelas novas de métricas contra os consolidados de que saem."""

from collections.abc import Sequence

from revarq.application.pull_request_sar_metrics import main_population
from revarq.domain.errors import ContractViolation
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord

__all__ = ["check_module_window_rows", "check_pull_request_rows"]


def check_pull_request_rows(
    rows: Sequence[PullRequestSarRecord], prs: Sequence[PullRequestRecord]
) -> None:
    """Chave única, ``pr_id`` presente em ``pr_dados`` e uma linha por PR da população.

    ``prs`` são os PRs de que a tabela foi calculada (já restritos aos repositórios titulares).
    """
    keys = [(row.repo_id.value, row.pr_id) for row in rows]
    if len(set(keys)) != len(keys):
        raise ContractViolation("metricas_pr_sar has a repeated (repo_id, pr_id) key")
    known = {(pr.repo_id.value, pr.pr_id) for pr in prs}
    unknown = sorted(set(keys) - known)
    if unknown:
        raise ContractViolation(
            f"metricas_pr_sar has pull requests missing from pr_dados: {unknown[:3]}"
        )
    expected = len(main_population(prs))
    if len(rows) != expected:
        raise ContractViolation(
            f"metricas_pr_sar has {len(rows)} rows, expected {expected} (the main population)"
        )


def check_module_window_rows(
    rows: Sequence[ModuleWindowSarRecord], windows: Sequence[ModuleWindowRecord]
) -> None:
    """Chave única e exatamente uma linha por linha de ``modulo_janela``."""
    keys = [(row.repo_id.value, row.module, row.window) for row in rows]
    if len(set(keys)) != len(keys):
        raise ContractViolation("metricas_modulo_janela has a repeated key")
    if len(rows) != len(windows):
        raise ContractViolation(
            f"metricas_modulo_janela has {len(rows)} rows, expected {len(windows)} (modulo_janela)"
        )
