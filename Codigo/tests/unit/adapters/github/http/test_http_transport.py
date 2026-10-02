import json
from types import MappingProxyType

import httpx
import pytest

from revarq.adapters.github.http.http_transport import HttpTransport
from revarq.adapters.github.http.http_types import HttpRequest
from revarq.domain.errors import TransientError

_URL = "https://api.github.com/graphql"


def _transport(handler: httpx.MockTransport) -> HttpTransport:
    return HttpTransport(httpx.Client(transport=handler))


def test_request_reaches_server_with_method_url_headers_and_body() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    request = HttpRequest(
        method="POST",
        url=_URL,
        scope="s",
        headers={"authorization": "Bearer t", "x-custom": "1"},
        json_body={"query": "{ a }", "variables": {"n": 1}},
    )

    _transport(httpx.MockTransport(handler)).send(request)

    (received,) = seen
    assert received.method == "POST"
    assert str(received.url) == _URL
    assert received.headers["authorization"] == "Bearer t"
    assert received.headers["x-custom"] == "1"
    assert json.loads(received.content) == {"query": "{ a }", "variables": {"n": 1}}


def test_nested_mapping_proxy_and_tuple_values_are_serialized() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    variables = MappingProxyType({"ids": (1, 2), "inner": MappingProxyType({"a": 1})})
    request = HttpRequest("POST", _URL, "s", json_body={"variables": variables})

    _transport(httpx.MockTransport(handler)).send(request)

    assert json.loads(seen[0].content) == {"variables": {"ids": [1, 2], "inner": {"a": 1}}}


def test_get_without_body_sends_no_content() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    _transport(httpx.MockTransport(handler)).send(HttpRequest("GET", _URL, "s"))

    assert seen[0].content == b""


def test_status_headers_and_body_are_passed_through() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(201, headers={"X-RateLimit-Remaining": "9"}, content=b"payload")

    response = _transport(httpx.MockTransport(handler)).send(HttpRequest("GET", _URL, "s"))

    assert response.status == 201
    assert response.header("x-ratelimit-remaining") == "9"
    assert response.body == b"payload"


def test_timeout_becomes_transient_error_with_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(TransientError, match=r"api\.github\.com"):
        _transport(httpx.MockTransport(handler)).send(HttpRequest("GET", _URL, "s"))


def test_connection_error_becomes_transient_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(TransientError, match=r"api\.github\.com"):
        _transport(httpx.MockTransport(handler)).send(HttpRequest("GET", _URL, "s"))


def test_server_error_is_returned_without_exception() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    response = _transport(httpx.MockTransport(handler)).send(HttpRequest("GET", _URL, "s"))

    assert response.status == 500


def test_token_is_not_in_transient_error_message() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    request = HttpRequest("GET", _URL, "s", headers={"authorization": "Bearer secret-token"})

    with pytest.raises(TransientError) as info:
        _transport(httpx.MockTransport(handler)).send(request)

    assert "secret-token" not in str(info.value)
