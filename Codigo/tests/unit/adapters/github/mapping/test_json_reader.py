from datetime import UTC, datetime

import pytest

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.errors import PermanentError


def test_path_of_root_and_children() -> None:
    reader = JsonReader({"a": {"b": {}}, "items": [{}]})

    assert reader.path == "$"
    assert reader.child("a").child("b").path == "$.a.b"
    assert reader.children("items")[0].path == "$.items[0]"


def test_has_is_true_for_present_keys_even_when_null() -> None:
    reader = JsonReader({"a": None, "b": 1})

    assert reader.has("a") is True
    assert reader.has("b") is True
    assert reader.has("c") is False


def test_optional_integer() -> None:
    assert JsonReader({"n": None}).optional_integer("n") is None
    assert JsonReader({"n": 4}).optional_integer("n") == 4
    with pytest.raises(PermanentError, match=r"\$\.n"):
        JsonReader({"n": True}).optional_integer("n")
    with pytest.raises(PermanentError, match=r"\$\.n: missing"):
        JsonReader({}).optional_integer("n")


def test_string_reads_value() -> None:
    assert JsonReader({"name": "abc"}).string("name") == "abc"


def test_string_missing_reports_path() -> None:
    with pytest.raises(PermanentError, match=r"\$\.name"):
        JsonReader({}).string("name")


def test_string_wrong_type_reports_path_with_prefix() -> None:
    with pytest.raises(PermanentError, match=r"\$\.repo\.name"):
        JsonReader({"repo": {"name": 3}}).child("repo").string("name")


def test_optional_string_accepts_explicit_null_only() -> None:
    reader = JsonReader({"a": None})

    assert reader.optional_string("a") is None
    assert JsonReader({"a": "x"}).optional_string("a") == "x"
    with pytest.raises(PermanentError, match=r"\$\.b: missing field"):
        reader.optional_string("b")


def test_optional_string_wrong_type() -> None:
    with pytest.raises(PermanentError, match=r"\$\.a"):
        JsonReader({"a": 1}).optional_string("a")


def test_integer_reads_value() -> None:
    assert JsonReader({"n": 7}).integer("n") == 7


def test_integer_rejects_bool() -> None:
    with pytest.raises(PermanentError, match=r"\$\.n"):
        JsonReader({"n": True}).integer("n")


def test_integer_rejects_string_and_missing() -> None:
    with pytest.raises(PermanentError):
        JsonReader({"n": "7"}).integer("n")
    with pytest.raises(PermanentError):
        JsonReader({}).integer("n")


def test_boolean_reads_value_and_rejects_int() -> None:
    assert JsonReader({"b": False}).boolean("b") is False
    with pytest.raises(PermanentError, match=r"\$\.b"):
        JsonReader({"b": 1}).boolean("b")


def test_datetime_parses_utc() -> None:
    value = JsonReader({"t": "2024-03-01T10:20:30Z"}).datetime("t")

    assert value == datetime(2024, 3, 1, 10, 20, 30, tzinfo=UTC)


def test_datetime_without_z_is_rejected() -> None:
    with pytest.raises(PermanentError, match=r"\$\.t"):
        JsonReader({"t": "2024-03-01T10:20:30+00:00"}).datetime("t")


def test_datetime_wrong_type_and_missing() -> None:
    with pytest.raises(PermanentError):
        JsonReader({"t": 5}).datetime("t")
    with pytest.raises(PermanentError):
        JsonReader({}).datetime("t")


def test_optional_datetime() -> None:
    assert JsonReader({"t": None}).optional_datetime("t") is None
    with pytest.raises(PermanentError, match=r"\$\.t: missing field"):
        JsonReader({}).optional_datetime("t")
    assert JsonReader({"t": "2024-03-01T10:20:30Z"}).optional_datetime("t") is not None
    with pytest.raises(PermanentError):
        JsonReader({"t": "yesterday"}).optional_datetime("t")


def test_child_and_optional_child() -> None:
    reader = JsonReader({"a": {"x": 1}, "n": None})

    assert reader.child("a").integer("x") == 1
    assert reader.optional_child("a") is not None
    assert reader.optional_child("n") is None
    with pytest.raises(PermanentError, match=r"\$\.missing: missing field"):
        reader.optional_child("missing")
    with pytest.raises(PermanentError, match=r"\$\.n"):
        reader.child("n")


def test_child_wrong_type() -> None:
    with pytest.raises(PermanentError, match=r"\$\.a"):
        JsonReader({"a": [1]}).child("a")
    with pytest.raises(PermanentError, match=r"\$\.a"):
        JsonReader({"a": 1}).optional_child("a")


def test_children_reads_objects_with_indexed_path() -> None:
    reader = JsonReader({"items": [{"v": 1}, {"v": "x"}]})

    items = reader.children("items")

    assert items[0].integer("v") == 1
    with pytest.raises(PermanentError, match=r"\$\.items\[1\]\.v"):
        items[1].integer("v")


def test_children_rejects_non_object_item_and_non_list() -> None:
    with pytest.raises(PermanentError, match=r"\$\.items\[1\]"):
        JsonReader({"items": [{}, 3]}).children("items")
    with pytest.raises(PermanentError, match=r"\$\.items"):
        JsonReader({"items": {}}).children("items")
    with pytest.raises(PermanentError):
        JsonReader({}).children("items")
