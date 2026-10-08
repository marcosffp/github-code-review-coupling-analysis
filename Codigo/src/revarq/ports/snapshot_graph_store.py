"""Porta de gravação do grafo de um snapshot: arestas, não resolvidos e módulos, juntos."""

from typing import Protocol

from revarq.domain.models.snapshot_graph import SnapshotGraph

__all__ = ["SnapshotGraphStore"]


class SnapshotGraphStore(Protocol):
    def save(self, graph: SnapshotGraph) -> None:
        """Troca as linhas do snapshot (repositório e janela) nas três tabelas.

        Garantia central: **as linhas de ``nao_resolvidos`` de um snapshot só existem depois de
        as arestas e os módulos dele estarem gravados**, então um snapshot com o registro está
        completo. No SQLite tudo vai numa transação; no CSV, um arquivo por vez, com o
        registro por último, e uma queda no meio deixa um snapshot sem registro, que é
        refeito por inteiro (as linhas do snapshot são sempre trocadas, nunca acumuladas).
        """
        ...
