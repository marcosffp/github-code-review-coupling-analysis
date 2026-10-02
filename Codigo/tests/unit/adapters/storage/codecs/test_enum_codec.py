import pytest

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.domain.errors import ContractViolation
from revarq.domain.models.repository_status import RepositoryStatus


def test_round_trip() -> None:
    codec = EnumCodec(RepositoryStatus)

    assert codec.encode(RepositoryStatus.EXTRACTOR_FAILURE) == "falha_extrator"
    assert codec.decode("reserva") is RepositoryStatus.RESERVE


def test_decode_rejects_unknown_value() -> None:
    with pytest.raises(ContractViolation, match="RepositoryStatus"):
        EnumCodec(RepositoryStatus).decode("aprovado")
