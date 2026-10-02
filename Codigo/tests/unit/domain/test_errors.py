import pytest

from revarq.domain.errors import (
    ConfigurationError,
    ContractViolation,
    PermanentError,
    RepositoryUnavailable,
    RevarqError,
    TransientError,
)


@pytest.mark.parametrize(
    "error_type", [TransientError, PermanentError, ContractViolation, ConfigurationError]
)
def test_every_pipeline_error_derives_from_base(error_type: type[RevarqError]) -> None:
    assert issubclass(error_type, RevarqError)


def test_repository_unavailable_is_a_permanent_error() -> None:
    assert issubclass(RepositoryUnavailable, PermanentError)


def test_transient_and_permanent_errors_are_independent() -> None:
    assert not issubclass(TransientError, PermanentError)
    assert not issubclass(PermanentError, TransientError)
