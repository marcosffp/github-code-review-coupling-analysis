from dataclasses import dataclass

import pytest

from revarq.adapters.storage.codecs.shared import INTEGER, TEXT_LIST
from revarq.adapters.storage.column import Column
from revarq.domain.errors import ContractViolation


@dataclass(frozen=True)
class _Row:
    size: int | None
    tags: tuple[str, ...]


def test_encodes_attribute_with_codec() -> None:
    assert Column("tamanho", "size", INTEGER).encode_from(_Row(3, ())) == "3"


def test_optional_missing_value_becomes_empty_cell() -> None:
    column = Column("tamanho", "size", INTEGER, optional=True)

    assert column.encode_from(_Row(None, ())) == ""
    assert column.decode("") is None


def test_required_missing_value_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="tamanho"):
        Column("tamanho", "size", INTEGER).encode_from(_Row(None, ()))


def test_required_empty_cell_is_delegated_to_codec() -> None:
    with pytest.raises(ContractViolation):
        Column("tamanho", "size", INTEGER).decode("")


def test_empty_list_is_an_empty_cell_even_when_required() -> None:
    column = Column("etiquetas", "tags", TEXT_LIST)

    assert column.encode_from(_Row(1, ())) == ""
    assert column.decode("") == ()


def test_required_list_column_round_trips_empty_tuple() -> None:
    column = Column("etiquetas", "tags", TEXT_LIST)
    cell = column.encode_from(_Row(1, ()))

    assert cell == ""
    assert column.decode(cell) == ()
