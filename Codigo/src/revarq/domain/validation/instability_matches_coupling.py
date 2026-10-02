"""Regra 3.9: ``i = ce / (ca + ce)`` e vazio se e somente se ``ca + ce = 0``."""

from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["InstabilityMatchesCoupling"]

_FILE = "acoplamento.csv"
_TOLERANCE = 5e-5
_FLOAT_SLACK = 1e-12


class InstabilityMatchesCoupling:
    code = "instability_matches_coupling"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        ordered = sorted(dataset.couplings, key=_order)
        return [
            Violation(self.code, _FILE, _key(record), message)
            for record in ordered
            if (message := _problem(record)) is not None
        ]


def _order(record: CouplingRecord) -> tuple[str, int, str]:
    return record.repo_id.value, record.release_index.position, record.module


def _key(record: CouplingRecord) -> str:
    return f"{record.repo_id.value}:{record.release_index.label}:{record.module}"


def _problem(record: CouplingRecord) -> str | None:
    total = record.afferent + record.efferent
    if total == 0:
        return None if record.instability is None else "instability must be empty when ca + ce = 0"
    if record.instability is None:
        return "instability must be present when ca + ce > 0"
    expected = record.efferent / total
    if abs(record.instability - expected) > _TOLERANCE + _FLOAT_SLACK:
        return f"instability {record.instability:.4f} differs from ce/(ca+ce) = {expected:.4f}"
    return None
