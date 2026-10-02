import re
from types import MappingProxyType

from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.github.http.request_fingerprint import request_fingerprint

_URL = "https://api.github.com/graphql"


def _post(body: dict[str, object] | None, headers: dict[str, str] | None = None) -> HttpRequest:
    return HttpRequest("POST", _URL, "s", headers=headers or {}, json_body=body)


def test_same_request_gives_same_hash() -> None:
    assert request_fingerprint(_post({"a": 1})) == request_fingerprint(_post({"a": 1}))


def test_hash_is_sha256_hex() -> None:
    assert re.fullmatch(r"[0-9a-f]{64}", request_fingerprint(_post({"a": 1})))


def test_key_order_in_body_does_not_change_hash() -> None:
    first = _post({"a": 1, "b": {"x": 1, "y": 2}})
    second = _post({"b": {"y": 2, "x": 1}, "a": 1})

    assert request_fingerprint(first) == request_fingerprint(second)


def test_headers_do_not_change_hash() -> None:
    plain = _post({"a": 1})
    authenticated = _post({"a": 1}, headers={"authorization": "Bearer secret"})

    assert request_fingerprint(plain) == request_fingerprint(authenticated)


def test_nested_mapping_proxy_and_tuple_values_match_plain_equivalents() -> None:
    proxied = _post({"v": MappingProxyType({"ids": (1, 2), "in": MappingProxyType({"a": 1})})})
    plain = _post({"v": {"ids": [1, 2], "in": {"a": 1}}})

    assert request_fingerprint(proxied) == request_fingerprint(plain)


def test_different_body_changes_hash() -> None:
    assert request_fingerprint(_post({"a": 1})) != request_fingerprint(_post({"a": 2}))


def test_different_method_or_url_changes_hash() -> None:
    base = HttpRequest("GET", _URL, "s")

    assert request_fingerprint(base) != request_fingerprint(HttpRequest("POST", _URL, "s"))
    assert request_fingerprint(base) != request_fingerprint(
        HttpRequest("GET", _URL + "?page=2", "s")
    )


def test_absent_body_differs_from_empty_body() -> None:
    assert request_fingerprint(_post(None)) != request_fingerprint(_post({}))


def test_scope_does_not_change_hash() -> None:
    first = HttpRequest("GET", _URL, "repo-1")
    second = HttpRequest("GET", _URL, "repo-2")

    assert request_fingerprint(first) == request_fingerprint(second)
