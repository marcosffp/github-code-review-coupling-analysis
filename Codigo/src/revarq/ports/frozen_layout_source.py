"""Porta do layout de módulos congelado de um repositório, como ``define-modules`` o gravou."""

from typing import Protocol

from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["FrozenLayoutSource"]


class FrozenLayoutSource(Protocol):
    def layout_of(self, repo: RepoId, language: Language) -> FrozenLayout:
        """O layout congelado do repositório, para aplicar por caminho a qualquer commit.

        Repositório sem layout gravado levanta ``PermanentError``.
        """
        ...
