from datetime import UTC, datetime

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.tag_mapping import (
    MappedItems,
    tag_from_ref,
    tags_from_refs,
)
from revarq.domain.models.sha import Sha
from revarq.domain.models.tag import Tag

_SHA_A = "a" * 40
_SHA_B = "b" * 40
_SHA_C = "c" * 40


def _commit(oid: str, date: str = "2024-05-06T07:08:09Z") -> dict[str, object]:
    return {"__typename": "Commit", "oid": oid, "committedDate": date}


def _lightweight(name: str, oid: str = _SHA_A) -> JsonReader:
    return JsonReader({"name": name, "target": _commit(oid)})


def test_lightweight_tag() -> None:
    result = tag_from_ref(_lightweight("v1.0"))

    assert result == Tag("v1.0", Sha(_SHA_A), datetime(2024, 5, 6, 7, 8, 9, tzinfo=UTC))


def test_annotated_tag_uses_the_commit_behind_it() -> None:
    node = JsonReader(
        {
            "name": "v2.0",
            "target": {
                "__typename": "Tag",
                "oid": _SHA_C,
                "target": _commit(_SHA_B, "2023-01-02T03:04:05Z"),
            },
        }
    )

    result = tag_from_ref(node)

    assert result == Tag("v2.0", Sha(_SHA_B), datetime(2023, 1, 2, 3, 4, 5, tzinfo=UTC))


def test_tag_pointing_to_tree_is_skipped_with_reason() -> None:
    node = JsonReader({"name": "tree-tag", "target": {"__typename": "Tree", "oid": _SHA_A}})

    result = tag_from_ref(node)

    assert isinstance(result, str)
    assert "tree-tag" in result
    assert "Tree" in result


def test_annotated_tag_pointing_to_blob_is_skipped() -> None:
    node = JsonReader(
        {
            "name": "blob-tag",
            "target": {
                "__typename": "Tag",
                "oid": _SHA_A,
                "target": {"__typename": "Blob", "oid": _SHA_B},
            },
        }
    )

    result = tag_from_ref(node)

    assert isinstance(result, str)
    assert "Blob" in result


def test_invalid_sha_is_skipped_with_reason() -> None:
    result = tag_from_ref(_lightweight("broken", oid="not-a-sha"))

    assert isinstance(result, str)
    assert "broken" in result
    assert "not-a-sha" in result


def test_invalid_date_is_skipped_with_reason() -> None:
    node = JsonReader({"name": "v9", "target": _commit(_SHA_A, "2024-05-06")})

    result = tag_from_ref(node)

    assert isinstance(result, str)
    assert "v9" in result
    assert "committedDate" in result


def test_missing_name_is_skipped_with_reason() -> None:
    result = tag_from_ref(JsonReader({"target": _commit(_SHA_A)}))

    assert isinstance(result, str)
    assert "name" in result


def test_mixture_keeps_order_of_items_and_reasons() -> None:
    nodes = [
        _lightweight("v1", _SHA_A),
        JsonReader({"name": "bad-1", "target": {"__typename": "Tree", "oid": _SHA_A}}),
        _lightweight("v2", _SHA_B),
        _lightweight("bad-2", "zzz"),
    ]

    result = tags_from_refs(nodes)

    assert [tag.name for tag in result.items] == ["v1", "v2"]
    assert len(result.skipped) == 2
    assert "bad-1" in result.skipped[0]
    assert "bad-2" in result.skipped[1]


def test_empty_input_yields_empty_result() -> None:
    assert tags_from_refs([]) == MappedItems(items=(), skipped=())
