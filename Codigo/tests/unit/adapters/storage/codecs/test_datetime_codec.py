from datetime import UTC, datetime

import pytest

from revarq.adapters.storage.codecs.datetime_codec import DateTimeCodec
from revarq.domain.errors import ContractViolation


def test_round_trip() -> None:
    codec = DateTimeCodec()
    moment = datetime(2025, 3, 14, 18, 22, 5, tzinfo=UTC)

    assert codec.encode(moment) == "2025-03-14T18:22:05Z"
    assert codec.decode("2025-03-14T18:22:05Z") == moment


def test_decode_rejects_other_formats() -> None:
    with pytest.raises(ContractViolation):
        DateTimeCodec().decode("14/03/2025")
