"""Leitura das decisões da versão atual dos critérios (8.2)."""

from revarq.domain.funnel.records import CRITERION_VERSION, FunnelDecisionRecord
from revarq.ports.storage import RecordReader

__all__ = ["CurrentDecisionReader"]


class CurrentDecisionReader:
    """Só as decisões da versão atual dos critérios.

    A chave de ``candidatos_decisao`` inclui ``versao_criterio``: reavaliar com uma versão nova
    acrescenta linhas e mantém as da anterior. Quem decide, confere prefixo ou mede lê só a atual.
    """

    def __init__(
        self, reader: RecordReader[FunnelDecisionRecord], version: str = CRITERION_VERSION
    ) -> None:
        self._reader = reader
        self._version = version

    def read_all(self) -> list[FunnelDecisionRecord]:
        return [r for r in self._reader.read_all() if r.criterion_version == self._version]
