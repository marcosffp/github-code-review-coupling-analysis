"""Contrato dos classificadores de arquivos de código de produção."""

from typing import Protocol

__all__ = ["ProductionFileClassifier"]


class ProductionFileClassifier(Protocol):
    def is_production(self, path: str) -> bool: ...
