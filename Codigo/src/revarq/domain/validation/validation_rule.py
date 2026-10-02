"""Contrato de uma regra de validação da seção 3.9."""

from typing import Protocol

from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["ValidationRule"]


class ValidationRule(Protocol):
    code: str

    def check(self, dataset: ContractDataset) -> list[Violation]: ...
