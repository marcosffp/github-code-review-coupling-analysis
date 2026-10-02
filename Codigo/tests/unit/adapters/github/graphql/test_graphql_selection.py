import pytest

from tests.fakes.graphql_selection import prune_to_selection, selection_shape

_COMMIT = {"__typename": "Commit", "oid": "abc", "message": "m", "extra": 1}
_TAG = {"__typename": "Tag", "oid": "def", "name": "t", "extra": 1}


def _prune(query: str, value: object) -> object:
    return prune_to_selection(value, selection_shape(query, "target"))


def test_fragment_fields_apply_only_to_the_matching_type() -> None:
    query = "query { target { __typename ... on Commit { oid } ... on Tag { name } } }"

    assert _prune(query, _COMMIT) == {"__typename": "Commit", "oid": "abc"}
    assert _prune(query, _TAG) == {"__typename": "Tag", "name": "t"}


def test_field_selected_only_under_the_wrong_fragment_is_pruned() -> None:
    query = "query { target { __typename ... on Tag { name } } }"

    assert _prune(query, _COMMIT) == {"__typename": "Commit"}


def test_fields_outside_fragments_always_apply() -> None:
    query = "query { target { oid ... on Tag { name } } }"

    assert _prune(query, _COMMIT) == {"oid": "abc"}


def test_fragments_apply_inside_lists() -> None:
    query = "query { target { ... on Commit { oid } } }"

    assert _prune(query, [_COMMIT, _TAG]) == [{"oid": "abc"}, {}]


def test_aliases_and_arguments_are_supported() -> None:
    query = 'query($a: String) { target { first: oid(x: "y", z: 1) } }'

    assert _prune(query, {"first": 1, "oid": 2}) == {"first": 1}


@pytest.mark.parametrize(
    ("query", "message"),
    [
        ("query { target { ...Frag } }", "named fragment"),
        ("query { target { oid @include(if: true) } }", "directives"),
        ("query { target { ... on Commit @skip(if: true) { oid } } }", "directives"),
        ("query { target { oid, name } }", "commas"),
    ],
)
def test_unsupported_syntax_is_rejected(query: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        selection_shape(query, "target")
