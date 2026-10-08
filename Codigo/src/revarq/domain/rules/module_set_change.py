"""Detecção de PR que cria ou remove módulos (protocolo 6.3, lição L22)."""

from collections.abc import Iterable

from revarq.domain.models.frozen_layout import FrozenLayout

__all__ = ["creates_or_removes_modules", "modules_present"]


def modules_present(layout: FrozenLayout, files: Iterable[str]) -> frozenset[str]:
    """Módulos do layout que têm ao menos um arquivo de produção em ``files``."""
    owners = (layout.module_of(path) for path in files)
    return frozenset(owner for owner in owners if owner is not None)


def creates_or_removes_modules(
    layout: FrozenLayout, files_before: Iterable[str], files_after: Iterable[str]
) -> bool:
    """Verdadeiro se o conjunto de módulos presentes difere entre os dois commits.

    Um módulo é criado quando o PR adiciona o seu primeiro arquivo de produção e removido
    quando tira o último. ``files_before`` e ``files_after`` são os arquivos rastreados do
    commit pai e do commit de merge; o layout é sempre o congelado, nunca o do commit.
    """
    return modules_present(layout, files_before) != modules_present(layout, files_after)
