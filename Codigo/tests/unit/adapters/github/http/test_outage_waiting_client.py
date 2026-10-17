from typing import Any

import httpx
import pytest

from revarq.adapters.github.http.http_transport import HttpTransport
from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.github.http.outage_waiting_client import OutageWaitingClient
from revarq.domain.errors import ContractViolation, NetworkUnreachable, TransientError
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_REQUEST = HttpRequest("GET", "https://api.github.com/x", "s")


def _client(
    script: list[Any],
    max_outage: int = 3600,
    notes: list[str] | None = None,
) -> tuple[OutageWaitingClient, FakeHttpClient, FakeSleeper]:
    fake = FakeHttpClient(script)
    sleeper = FakeSleeper(FakeClock())
    notify = None if notes is None else notes.append
    return OutageWaitingClient(fake, sleeper, max_outage, notify), fake, sleeper


def test_waits_for_the_network_and_then_succeeds() -> None:
    down = NetworkUnreachable("ConnectError")
    client, fake, sleeper = _client([down, down, json_response({"ok": 1})])

    response = client.send(_REQUEST)

    assert response.status == 200
    assert len(fake.requests) == 3
    assert sleeper.sleeps == [15.0, 30.0]


def test_the_wait_is_capped_at_five_minutes() -> None:
    down = NetworkUnreachable("x")
    client, _, sleeper = _client([down] * 7 + [json_response({})])

    client.send(_REQUEST)

    assert sleeper.sleeps == [15.0, 30.0, 60.0, 120.0, 240.0, 300.0, 300.0]


def test_gives_up_when_the_outage_lasts_longer_than_the_limit() -> None:
    down = NetworkUnreachable("ConnectError")
    client, fake, sleeper = _client([down] * 10, max_outage=60)

    with pytest.raises(NetworkUnreachable):
        client.send(_REQUEST)

    assert sleeper.sleeps == [15.0, 30.0]
    assert len(fake.requests) == 3


def test_zero_disables_the_wait() -> None:
    client, fake, sleeper = _client([NetworkUnreachable("x")], max_outage=0)

    with pytest.raises(NetworkUnreachable):
        client.send(_REQUEST)

    assert sleeper.sleeps == []
    assert len(fake.requests) == 1


def test_other_transient_errors_are_not_retried_here() -> None:
    client, fake, sleeper = _client([TransientError("HTTP 502")])

    with pytest.raises(TransientError):
        client.send(_REQUEST)

    assert sleeper.sleeps == []
    assert len(fake.requests) == 1


def test_the_first_wait_is_announced_once_in_a_while() -> None:
    notes: list[str] = []
    down = NetworkUnreachable("ConnectError")
    client, _, _ = _client([down, down, json_response({})], notes=notes)

    client.send(_REQUEST)

    assert len(notes) == 1
    assert "network unreachable" in notes[0]


def test_negative_limit_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        OutageWaitingClient(FakeHttpClient([]), FakeSleeper(FakeClock()), -1)


def test_a_refused_connection_is_reported_as_network_unreachable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    transport = HttpTransport(httpx.Client(transport=httpx.MockTransport(refuse)))

    with pytest.raises(NetworkUnreachable):
        transport.send(_REQUEST)


def test_a_read_timeout_stays_an_ordinary_transient_error() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    transport = HttpTransport(httpx.Client(transport=httpx.MockTransport(slow)))

    with pytest.raises(TransientError) as caught:
        transport.send(_REQUEST)

    assert not isinstance(caught.value, NetworkUnreachable)
