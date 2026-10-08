"""Marcas de forma do PR: em pilha e grande (protocolo 7.2)."""

from typing import Final

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_blank

__all__ = ["LARGE_PULL_REQUEST_FILES", "is_large", "is_stacked"]

LARGE_PULL_REQUEST_FILES: Final = 100
"""Número de arquivos alterados a partir do qual o PR é marcado como grande."""


def is_stacked(base_ref: str, default_branch: str) -> bool:
    """PR em pilha: a base não é o branch padrão (comparação exata, com maiúsculas)."""
    require_non_blank(base_ref, "base_ref")
    require_non_blank(default_branch, "default_branch")
    return base_ref != default_branch


def is_large(changed_files: int, threshold: int = LARGE_PULL_REQUEST_FILES) -> bool:
    """PR grande: ``changed_files`` ≥ ``threshold`` (padrão ``LARGE_PULL_REQUEST_FILES``)."""
    if changed_files < 0:
        raise ContractViolation(f"changed_files must not be negative, got {changed_files}")
    return changed_files >= threshold
