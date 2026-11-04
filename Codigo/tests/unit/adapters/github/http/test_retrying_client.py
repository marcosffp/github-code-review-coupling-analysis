import pytest

from revarq.adapters.github.http.http_types import HttpRequest
from revarq.adapters.github.http.retrying_client import RetryingClient
from revarq.domain.errors import ContractViolation, TransientError
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_http_client import FakeHttpClient, json_response

_REQUEST = HttpRequest("GET", "https://api.github.com/x", "s")


def _client(
    script: list,  # type: ignore[type-arg]
    *,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    jitter: float = 1.0,
) -> tuple[RetryingClient, FakeHttpClient, FakeSleeper]:
    fake = FakeHttpClient(script)
    sleeper = FakeSleeper(FakeClock())
    client = RetryingClient(
        fake,
        sleeper,
        max_retries=max_retries,
        base_delay=base_delay,
        max_delay=max_delay,
        jitter=lambda: jitter,
    )
    return client, fake, sleeper


def test_retries_502_then_returns_200_after_one_sleep() -> None:
    client, fake, sleeper = _client([json_response({}, status=502), json_response({"ok": 1})])

    response = client.send(_REQUEST)

    assert response.status == 200
    assert len(fake.requests) == 2
    assert sleeper.sleeps == [1.5]


def test_retries_408() -> None:
    client, _, sleeper = _client([json_response({}, status=408), json_response({})])

    assert client.send(_REQUEST).status == 200
    assert len(sleeper.sleeps) == 1


def test_retries_transient_error_from_inner() -> None:
    client, _, sleeper = _client([TransientError("net"), json_response({})])

    assert client.send(_REQUEST).status == 200
    assert len(sleeper.sleeps) == 1


def test_delays_grow_exponentially_and_respect_max_delay() -> None:
    script = [json_response({}, status=500) for _ in range(5)] + [json_response({})]
    client, _, sleeper = _client(script, max_retries=5, base_delay=1.0, max_delay=5.0)

    client.send(_REQUEST)

    assert sleeper.sleeps == [1.5, 3.0, 6.0, 7.5, 7.5]


def test_very_large_max_retries_does_not_overflow_the_delay() -> None:
    attempts = 1100
    script = [json_response({}, status=500) for _ in range(attempts)] + [json_response({})]
    client, _, sleeper = _client(script, max_retries=attempts, max_delay=60.0)

    assert client.send(_REQUEST).status == 200
    assert len(sleeper.sleeps) == attempts
    assert sleeper.sleeps[-1] == 90.0


def test_jitter_scales_delay_between_half_and_one_and_a_half() -> None:
    low, _, low_sleeper = _client([json_response({}, status=500), json_response({})], jitter=0.0)
    high, _, high_sleeper = _client([json_response({}, status=500), json_response({})], jitter=1.0)

    low.send(_REQUEST)
    high.send(_REQUEST)

    assert low_sleeper.sleeps == [0.5]
    assert high_sleeper.sleeps == [1.5]


def test_exhausted_status_retries_raise_transient_error_with_status() -> None:
    client, fake, sleeper = _client(
        [json_response({}, status=503) for _ in range(3)], max_retries=2
    )

    with pytest.raises(TransientError, match="503"):
        client.send(_REQUEST)

    assert len(fake.requests) == 3
    assert len(sleeper.sleeps) == 2


def test_exhausted_transient_errors_reraise_the_last_one() -> None:
    last = TransientError("last")
    client, fake, _ = _client([TransientError("first"), last], max_retries=1)

    with pytest.raises(TransientError) as info:
        client.send(_REQUEST)

    assert info.value is last
    assert len(fake.requests) == 2


@pytest.mark.parametrize("status", [403, 404, 429, 301, 200])
def test_non_retryable_responses_are_returned_without_retry(status: int) -> None:
    client, fake, sleeper = _client([json_response({}, status=status)])

    assert client.send(_REQUEST).status == status
    assert len(fake.requests) == 1
    assert sleeper.sleeps == []


def test_zero_max_retries_does_not_retry() -> None:
    client, fake, sleeper = _client([json_response({}, status=500)], max_retries=0)

    with pytest.raises(TransientError):
        client.send(_REQUEST)

    assert len(fake.requests) == 1
    assert sleeper.sleeps == []


def test_negative_max_retries_is_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        _client([], max_retries=-1)


@pytest.mark.parametrize(("base", "maximum"), [(-1.0, 1.0), (1.0, -1.0)])
def test_negative_delays_are_contract_violations(base: float, maximum: float) -> None:
    with pytest.raises(ContractViolation):
        _client([], base_delay=base, max_delay=maximum)


@pytest.mark.parametrize("jitter", [-0.1, 1.1])
def test_jitter_out_of_range_is_contract_violation(jitter: float) -> None:
    client, _, _ = _client([json_response({}, status=500), json_response({})], jitter=jitter)

    with pytest.raises(ContractViolation):
        client.send(_REQUEST)
