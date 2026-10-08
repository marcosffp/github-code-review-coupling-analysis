"""Porta de leitura do contrato de dados de um integrante (arquivos ``_Pn``)."""

from dataclasses import dataclass
from typing import Protocol

from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["ContractSource", "LoadedContract"]


@dataclass(frozen=True, slots=True)
class LoadedContract:
    """Dataset lido e as violações encontradas durante a leitura."""

    dataset: ContractDataset
    violations: tuple[Violation, ...]


class ContractSource(Protocol):
    def load(self, member: Member, justified: frozenset[RepoId]) -> LoadedContract:
        """Lê os vinte arquivos do integrante, sem levantar por dado ruim.

        São os seis do contrato, ``snapshots``, as cinco tabelas de detalhe do PR, as duas do
        layout de módulos, as três do grafo por snapshot, ``pr_arestas``, ``modulo_janela`` e
        ``diff_local``.

        Chave duplicada e erro de formato viram violações. Arquivo ausente vira
        conjunto vazio. ``justified`` são os repositórios com poucos PRs justificados.
        """
        ...
