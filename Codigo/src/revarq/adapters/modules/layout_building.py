"""Construção do ``ModuleLayout`` a partir de dados do repositório."""

from collections.abc import Mapping

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.module_layout import ModuleLayout

__all__ = ["build_layout"]


def build_layout(roots: Mapping[str, str]) -> ModuleLayout:
    """Monta o layout; raiz ou nome inválido vindo do repositório é ``PermanentError``."""
    try:
        return ModuleLayout(roots)
    except ContractViolation as error:
        raise PermanentError(f"invalid module layout in repository: {error}") from error
