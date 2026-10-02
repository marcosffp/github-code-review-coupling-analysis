"""Conversão de dado ruim de um repositório em falha daquela unidade."""

from collections.abc import Iterator
from contextlib import contextmanager

from revarq.domain.errors import ContractViolation, PermanentError

__all__ = ["as_unit_error"]


@contextmanager
def as_unit_error(unit: str) -> Iterator[None]:
    """Re-levanta ``ContractViolation`` como ``PermanentError`` da unidade.

    A exceção original fica encadeada. Qualquer outra exceção passa sem mudança.
    """
    try:
        yield
    except ContractViolation as violation:
        raise PermanentError(f"{unit}: {violation}") from violation
