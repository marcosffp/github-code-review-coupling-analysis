import pytest

from revarq.application.unit_error import as_unit_error
from revarq.domain.errors import ContractViolation, PermanentError, TransientError


def test_contract_violation_becomes_chained_permanent_error() -> None:
    original = ContractViolation("bad row")

    with pytest.raises(PermanentError) as caught, as_unit_error("octo__alpha"):
        raise original

    assert str(caught.value) == "octo__alpha: bad row"
    assert caught.value.__cause__ is original


def test_permanent_error_passes_unchanged() -> None:
    original = PermanentError("boom")

    with pytest.raises(PermanentError) as caught, as_unit_error("unit"):
        raise original

    assert caught.value is original


def test_transient_error_passes_unchanged() -> None:
    original = TransientError("later")

    with pytest.raises(TransientError) as caught, as_unit_error("unit"):
        raise original

    assert caught.value is original


def test_other_exceptions_pass_unchanged() -> None:
    with pytest.raises(KeyError), as_unit_error("unit"):
        raise KeyError("x")


def test_no_exception_does_nothing() -> None:
    with as_unit_error("unit"):
        value = 1

    assert value == 1
