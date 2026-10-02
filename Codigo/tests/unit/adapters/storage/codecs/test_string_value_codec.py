import pytest

from revarq.adapters.storage.codecs.string_value_codec import StringValueCodec
from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId


def test_round_trips_repo_id() -> None:
    codec = StringValueCodec(RepoId.parse)

    assert codec.encode(RepoId("psf", "requests")) == "psf__requests"
    assert codec.decode("psf__requests") == RepoId("psf", "requests")


def test_round_trips_release_index() -> None:
    codec = StringValueCodec(ReleaseIndex.parse)

    assert codec.encode(ReleaseIndex(2)) == "R2"
    assert codec.decode("R2") == ReleaseIndex(2)


def test_parser_errors_propagate() -> None:
    with pytest.raises(ContractViolation):
        StringValueCodec(ReleaseIndex.parse).decode("X")
