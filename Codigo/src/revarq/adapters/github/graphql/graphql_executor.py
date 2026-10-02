"""Contrato mínimo de quem executa uma consulta GraphQL."""

from collections.abc import Mapping
from typing import Protocol

__all__ = ["GraphQLExecutor"]


class GraphQLExecutor(Protocol):
    def execute(
        self, query: str, variables: Mapping[str, object], scope: str
    ) -> Mapping[str, object]: ...
