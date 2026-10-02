from dataclasses import dataclass

import pytest

from revarq.adapters.storage.codecs.shared import INTEGER, TEXT
from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.errors import ContractViolation


@dataclass(frozen=True)
class _Point:
    label: str
    size: int | None


def _schema() -> Schema[_Point]:
    return Schema(
        name="pontos",
        folder="dados",
        record_type=_Point,
        columns=(
            Column("rotulo", "label", TEXT),
            Column("tamanho", "size", INTEGER, optional=True),
        ),
        key=("rotulo",),
    )


def test_header_follows_column_order() -> None:
    assert _schema().header == ("rotulo", "tamanho")


def test_encode_and_decode_round_trip() -> None:
    schema = _schema()
    row = schema.encode(_Point("a", None))

    assert row == {"rotulo": "a", "tamanho": ""}
    assert schema.decode(row) == _Point("a", None)


def test_key_of_extracts_key_cells() -> None:
    assert _schema().key_of({"rotulo": "a", "tamanho": "1"}) == ("a",)


def test_rejects_duplicated_columns() -> None:
    with pytest.raises(ContractViolation, match="duplicated"):
        Schema(
            name="x",
            folder="dados",
            record_type=_Point,
            columns=(Column("rotulo", "label", TEXT), Column("rotulo", "size", INTEGER)),
            key=("rotulo",),
        )


def test_rejects_key_with_unknown_column() -> None:
    with pytest.raises(ContractViolation, match="key"):
        Schema(
            name="x",
            folder="dados",
            record_type=_Point,
            columns=(Column("rotulo", "label", TEXT),),
            key=("id",),
        )


def test_decode_rejects_row_missing_a_column() -> None:
    with pytest.raises(ContractViolation, match=r"pontos.*tamanho"):
        _schema().decode({"rotulo": "a"})


def test_key_of_rejects_row_missing_a_key_column() -> None:
    with pytest.raises(ContractViolation, match=r"pontos.*rotulo"):
        _schema().key_of({"tamanho": "1"})


def test_rejects_column_attribute_unknown_to_record_type() -> None:
    with pytest.raises(ContractViolation, match="lable"):
        Schema(
            name="x",
            folder="dados",
            record_type=_Point,
            columns=(Column("rotulo", "lable", TEXT),),
            key=("rotulo",),
        )


def test_rejects_empty_key() -> None:
    with pytest.raises(ContractViolation, match="key"):
        Schema(
            name="x",
            folder="dados",
            record_type=_Point,
            columns=(Column("rotulo", "label", TEXT),),
            key=(),
        )
