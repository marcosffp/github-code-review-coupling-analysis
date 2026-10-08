"""Corpo de uma resposta 200: não-JSON vira erro transitório com retry; limite secundário espera."""

import pytest

from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.rate_limit_headers import is_rate_limited
from revarq.adapters.github.http.rate_limited_client import RateLimitedClient
from revarq.adapters.github.http.retrying_client import RetryingClient
from revarq.adapters.github.http.token_pool import TokenPool
from revarq.domain.errors import TransientError
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_REQUEST = HttpRequest("POST", "https://api.github.com/graphql", "s", json_body={"query": "{ a }"})
_SECONDARY = {"message": "You have exceeded a secondary rate limit."}


def _body(raw: bytes, status: int = 200) -> HttpResponse:
    return HttpResponse(status=status, headers={}, body=raw)


def _retrying(
    script: list[HttpResponse | Exception], max_retries: int = 3
) -> tuple[RetryingClient, FakeHttpClient, FakeSleeper]:
    fake = FakeHttpClient(script)
    sleeper = FakeSleeper(FakeClock())
    client = RetryingClient(fake, sleeper, max_retries, jitter=lambda: 1.0)
    return client, fake, sleeper


@pytest.mark.parametrize("raw", [b"<html>Bad gateway</html>", b"", b'{"data": '])
def test_a_200_whose_body_is_not_json_is_retried(raw: bytes) -> None:
    client, fake, sleeper = _retrying([_body(raw), json_response({"data": {}})])

    assert client.send(_REQUEST).status == 200
    assert len(fake.requests) == 2
    assert sleeper.sleeps == [1.0]


def test_a_200_that_stays_non_json_becomes_a_transient_error() -> None:
    client, fake, _ = _retrying([_body(b"<html>") for _ in range(3)], max_retries=2)

    with pytest.raises(TransientError, match="not valid JSON"):
        client.send(_REQUEST)

    assert len(fake.requests) == 3


@pytest.mark.parametrize("raw", [b"[1, 2]", b"null", b'{"data": {}}'])
def test_a_200_with_any_valid_json_is_returned_without_retry(raw: bytes) -> None:
    client, fake, sleeper = _retrying([_body(raw)])

    assert client.send(_REQUEST).status == 200
    assert len(fake.requests) == 1
    assert sleeper.sleeps == []


def test_a_non_200_non_json_body_is_left_to_the_other_decorators() -> None:
    client, fake, _ = _retrying([_body(b"Forbidden", status=403)])

    assert client.send(_REQUEST).status == 403
    assert len(fake.requests) == 1


def test_a_200_with_a_secondary_rate_limit_message_and_no_data_is_rate_limited() -> None:
    assert is_rate_limited(json_response(_SECONDARY))


def test_a_200_with_data_is_not_rate_limited_even_if_it_mentions_the_phrase() -> None:
    response = json_response({"data": {"x": 1}, "message": "a secondary rate limit was mentioned"})

    assert not is_rate_limited(response)


def test_a_200_with_a_secondary_rate_limit_message_waits_and_resends() -> None:
    fake = FakeHttpClient([json_response(_SECONDARY), json_response(_SECONDARY), json_response({})])
    sleeper = FakeSleeper(FakeClock())
    client = RateLimitedClient(fake, TokenPool(["t"]), FakeClock(), sleeper, 0, 3)

    assert client.send(_REQUEST).status == 200
    assert sleeper.sleeps == [60.0, 120.0]
    assert len(fake.requests) == 3
