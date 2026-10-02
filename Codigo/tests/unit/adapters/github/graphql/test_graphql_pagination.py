import pytest

from revarq.adapters.github.graphql.graphql_client import GraphQLClient
from revarq.adapters.github.graphql.graphql_pagination import paginate_connection
from revarq.adapters.github.http.http_types import HttpResponse
from revarq.domain.errors import ContractViolation, PermanentError
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_QUERY = "query($after: String) { repository { refs(after: $after) { nodes { name } } } }"
_PATH = ("repository", "refs")


def _connection(
    names: list[str], has_next: bool = False, end_cursor: str | None = None
) -> HttpResponse:
    connection = {
        "nodes": [{"name": name} for name in names],
        "pageInfo": {"hasNextPage": has_next, "endCursor": end_cursor},
    }
    return json_response({"data": {"repository": {"refs": connection}}})


def _paginate(*responses: HttpResponse) -> tuple[list[str], FakeHttpClient]:
    fake = FakeHttpClient(responses)
    items = paginate_connection(
        GraphQLClient(fake, "https://api.github.com/graphql"), _QUERY, {"owner": "o"}, "s", _PATH
    )
    return [str(node["name"]) for node in items], fake


def test_single_page() -> None:
    names, fake = _paginate(_connection(["a", "b"]))

    assert names == ["a", "b"]
    assert len(fake.requests) == 1


def test_first_request_has_null_after_and_keeps_other_variables() -> None:
    _, fake = _paginate(_connection(["a"]))

    body = fake.requests[0].json_body
    assert body is not None
    assert body["variables"] == {"owner": "o", "after": None}
    assert body["query"] == _QUERY


def test_three_pages_use_the_right_cursors() -> None:
    names, fake = _paginate(
        _connection(["a"], True, "c1"),
        _connection(["b"], True, "c2"),
        _connection(["c"], False, "c3"),
    )

    assert names == ["a", "b", "c"]
    afters = [(r.json_body or {})["variables"] for r in fake.requests]
    assert [v["after"] for v in afters] == [None, "c1", "c2"]  # type: ignore[index]


def test_empty_connection_yields_nothing() -> None:
    names, fake = _paginate(_connection([]))

    assert names == []
    assert len(fake.requests) == 1


def test_is_lazy() -> None:
    fake = FakeHttpClient([_connection(["a"], True, "c1"), _connection(["b"])])
    client = GraphQLClient(fake, "https://api.github.com/graphql")

    iterator = paginate_connection(client, _QUERY, {}, "s", _PATH)
    next(iterator)

    assert len(fake.requests) == 1


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"repository": None},
        {"repository": {"refs": None}},
        {"repository": {"refs": []}},
        {"repository": {"refs": {"nodes": "x", "pageInfo": {}}}},
        {"repository": {"refs": {"nodes": []}}},
        {"repository": {"refs": {"nodes": [], "pageInfo": {"hasNextPage": "no"}}}},
        {"repository": {"refs": {"nodes": [None], "pageInfo": {"hasNextPage": False}}}},
    ],
)
def test_wrong_shape_is_permanent_error(data: dict[str, object]) -> None:
    with pytest.raises(PermanentError):
        _paginate(json_response({"data": data}))


def test_wrong_path_is_permanent_error() -> None:
    fake = FakeHttpClient([_connection(["a"])])
    client = GraphQLClient(fake, "https://api.github.com/graphql")

    with pytest.raises(PermanentError, match="other"):
        list(paginate_connection(client, _QUERY, {}, "s", ("repository", "other")))


def test_next_page_without_cursor_is_permanent_error() -> None:
    with pytest.raises(PermanentError, match="endCursor"):
        _paginate(_connection(["a"], True, None))


def test_repeated_cursor_is_permanent_error() -> None:
    with pytest.raises(PermanentError, match="cursor"):
        _paginate(_connection(["a"], True, "c1"), _connection(["b"], True, "c1"))


def test_empty_path_is_contract_violation() -> None:
    client = GraphQLClient(FakeHttpClient([]), "https://api.github.com/graphql")

    with pytest.raises(ContractViolation):
        paginate_connection(client, _QUERY, {}, "s", ())
