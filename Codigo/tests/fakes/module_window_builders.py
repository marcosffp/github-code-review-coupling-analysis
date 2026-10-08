"""Fábricas das linhas de ``modulo_janela`` para os testes."""

from typing import Any

from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["module_window_row"]


def module_window_row(
    module: str = "core", window: int = 24, full_name: str = "o/r", **overrides: Any
) -> ModuleWindowRecord:
    """Linha coerente: ``b`` 3 contra 2 na janela anterior, 1 PR tocou de 2 PRs ``ok`` de 3.

    Para a janela 1, passe os cinco valores de crescimento como ``None``.
    """
    fields: dict[str, Any] = {
        "repo_id": RepoId.from_full_name(full_name),
        "module": module,
        "window": window,
        "file_count": 4,
        "previous_window": window - 1,
        "boundary": 3,
        "previous_boundary": 2,
        "relative_growth": 0.5,
        "absolute_growth": 1,
        "growth_per_30_days": 1.0,
        "prs_touching": 1,
        "prs_in_window": 3,
        "prs_ok_in_window": 2,
    }
    return ModuleWindowRecord(**{**fields, **overrides})
