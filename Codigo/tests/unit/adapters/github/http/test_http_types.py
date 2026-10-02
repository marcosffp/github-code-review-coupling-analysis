import json
from types import MappingProxyType

import pytest

from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.domain.errors import ContractViolation, PermanentError

_URL = "https://api.github.com/graphql"


def _request(**overrides: object) -> HttpRequest:
    fields: dict[str, object] = {"method": "POST", "url": _URL, "scope": "repo-1"}
    fields.update(overrides)
    return HttpRequest(**fields)  # type: ignore[arg-type]


def test_method_is_normalized_to_upper_case() -> None:
    assert _request(method="get").method == "GET"


def test_unsupported_method_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        _request(method="DELETE")


@pytest.mark.parametrize("url", ["http://api.github.com/x", "/relative", "https://", "ftp://x/y"])
def test_non_https_or_relative_url_is_rejected(url: str) -> None:
    with pytest.raises(ContractViolation):
        _request(url=url)


@pytest.mark.parametrize("scope", ["", ".", "a/b", "a\\b", "..", "x..y"])
def test_unsafe_scope_is_rejected(scope: str) -> None:
    with pytest.raises(ContractViolation):
        _request(scope=scope)


def test_with_header_returns_copy_without_changing_original() -> None:
    original = _request(headers={"accept": "x"})

    copy = original.with_header("authorization", "Bearer t")

    assert dict(original.headers) == {"accept": "x"}
    assert dict(copy.headers) == {"accept": "x", "authorization": "Bearer t"}
    assert copy.url == original.url


def test_request_mappings_are_frozen() -> None:
    request = _request(headers={"a": "b"}, json_body={"k": 1})
    headers: dict[str, str] = request.headers  # type: ignore[assignment]
    with pytest.raises(TypeError):
        headers["c"] = "d"
    assert request.json_body is not None
    body: dict[str, object] = request.json_body  # type: ignore[assignment]
    with pytest.raises(TypeError):
        body["k"] = 2


def test_request_mappings_do_not_alias_caller_data() -> None:
    source = {"a": "b"}
    request = _request(headers=source)

    source["a"] = "changed"

    assert request.headers["a"] == "b"


def test_with_header_replaces_existing_header_case_insensitively() -> None:
    original = _request(headers={"Authorization": "Bearer old", "accept": "x"})

    replaced = original.with_header("authorization", "Bearer new")

    assert dict(replaced.headers) == {"accept": "x", "authorization": "Bearer new"}


def test_nested_mappings_and_sequences_become_plain_json_types() -> None:
    inner = MappingProxyType({"a": 1})
    request = _request(json_body={"variables": MappingProxyType({"ids": (1, 2), "inner": inner})})

    assert request.json_body is not None
    assert (
        json.dumps(dict(request.json_body)) == '{"variables": {"ids": [1, 2], "inner": {"a": 1}}}'
    )


def test_nested_body_does_not_alias_caller_data() -> None:
    nested: dict[str, list[int]] = {"a": [1]}
    request = _request(json_body={"k": nested})

    nested["a"].append(2)

    assert request.json_body == {"k": {"a": [1]}}


def test_request_repr_hides_headers() -> None:
    request = _request().with_header("authorization", "Bearer secret-token")

    assert "secret-token" not in repr(request)


def test_response_headers_are_found_case_insensitively() -> None:
    response = HttpResponse(status=200, headers={"X-RateLimit-Remaining": "5"}, body=b"{}")

    assert response.header("x-ratelimit-remaining") == "5"
    assert response.header("X-RATELIMIT-REMAINING") == "5"
    assert response.header("missing") is None


def test_response_json_returns_object() -> None:
    assert dict(HttpResponse(200, {}, b'{"a": 1}').json()) == {"a": 1}


def test_response_json_with_list_body_is_permanent_error() -> None:
    with pytest.raises(PermanentError):
        HttpResponse(200, {}, b"[1, 2]").json()


def test_response_json_with_invalid_body_is_permanent_error() -> None:
    with pytest.raises(PermanentError):
        HttpResponse(200, {}, b"not json").json()


def test_response_json_with_non_utf8_body_is_permanent_error() -> None:
    with pytest.raises(PermanentError):
        HttpResponse(200, {}, b"\xff\xfe").json()
