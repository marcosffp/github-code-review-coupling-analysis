import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _coupling(instability: float | None, afferent: int = 1, efferent: int = 3) -> CouplingRecord:
    return CouplingRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(1),
        commit_sha=Sha("a" * 40),
        module="core",
        afferent=afferent,
        efferent=efferent,
        instability=instability,
        extractor="grimp 3.5",
    )


@pytest.mark.parametrize("instability", [0.0, 0.75, 1.0, None])
def test_accepts_instability_in_unit_interval_or_missing(instability: float | None) -> None:
    assert _coupling(instability).instability == instability


@pytest.mark.parametrize("instability", [-0.01, 1.01])
def test_rejects_instability_out_of_range(instability: float) -> None:
    with pytest.raises(ContractViolation, match="instability"):
        _coupling(instability)


def test_rejects_negative_afferent() -> None:
    with pytest.raises(ContractViolation, match="afferent"):
        _coupling(0.5, afferent=-1)


def test_rejects_negative_efferent() -> None:
    with pytest.raises(ContractViolation, match="efferent"):
        _coupling(0.5, efferent=-1)
