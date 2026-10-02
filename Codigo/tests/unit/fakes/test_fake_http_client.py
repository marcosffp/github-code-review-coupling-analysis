import pytest

from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from tests.fakes.fake_http_client import FakeHttpClient, json_response, rate_headers


def _request(scope: str = "repo-1") -> HttpRequest:
    return HttpRequest(method="GET", url="https://api.github.com/x", scope=scope)


def test_returns_responses_in_order() -> None:
    first, second = json_response({"n": 1}), json_response({"n": 2})
    client = FakeHttpClient([first, second])

    assert client.send(_request()) is first
    assert client.send(_request()) is second


def test_raises_scripted_exception() -> None:
    client = FakeHttpClient([RuntimeError("boom"), json_response({})])

    with pytest.raises(RuntimeError, match="boom"):
        client.send(_request())

    assert client.send(_request()).status == 200


def test_records_requests() -> None:
    client = FakeHttpClient([json_response({}), json_response({})])
    first, second = _request("a"), _request("b")

    client.send(first)
    client.send(second)

    assert client.requests == [first, second]


def test_exhausted_script_fails() -> None:
    client = FakeHttpClient([])

    with pytest.raises(AssertionError):
        client.send(_request())


def test_exhausted_script_still_records_request() -> None:
    client = FakeHttpClient([])
    request = _request()

    with pytest.raises(AssertionError):
        client.send(request)

    assert client.requests == [request]


def test_json_response_serializes_body_and_headers() -> None:
    response = json_response({"a": 1}, status=201, headers={"X-Y": "z"})

    assert response == HttpResponse(201, {"x-y": "z"}, b'{"a": 1}')
    assert response.json() == {"a": 1}


def test_rate_headers_use_github_names() -> None:
    assert rate_headers(remaining=7, reset_epoch=1_700_000_000) == {
        "x-ratelimit-remaining": "7",
        "x-ratelimit-reset": "1700000000",
    }
