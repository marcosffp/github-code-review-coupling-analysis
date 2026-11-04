import threading
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.rate_limited_client import RateLimitedClient
from revarq.adapters.github.http.token_pool import TokenPool
from revarq.domain.errors import ContractViolation, TransientError
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_http_client import FakeHttpClient, json_response, rate_headers

_GRAPHQL = HttpRequest("POST", "https://api.github.com/graphql", "s", json_body={"query": "{ a }"})
_SEARCH = HttpRequest("GET", "https://api.github.com/search/repositories?q=x", "s")
_CORE = HttpRequest("GET", "https://api.github.com/repos/o/r", "s")
_REQUEST = _GRAPHQL
_START = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp())
_SECONDARY_BODY = {"message": "You have exceeded a secondary rate limit."}


def _limited(reset_in: int, status: int = 403) -> HttpResponse:
    """Resposta de rate limit esgotado, com reset `reset_in` segundos após o início do relógio."""
    return json_response({}, status=status, headers=rate_headers(0, _START + reset_in))


def _secondary(extra: dict[str, str] | None = None) -> HttpResponse:
    headers = {**rate_headers(4000, _START + 3600), **(extra or {})}
    return json_response(_SECONDARY_BODY, status=403, headers=headers)


def _ok(remaining: int | None = None, reset_in: int = 0, limit: int | None = None) -> HttpResponse:
    if remaining is None:
        return json_response({"ok": 1})
    headers = rate_headers(remaining, _START + reset_in)
    if limit is not None:
        headers["x-ratelimit-limit"] = str(limit)
    return json_response({"ok": 1}, headers=headers)


class _Rig:
    def __init__(
        self,
        script: Sequence[HttpResponse | Exception],
        tokens: list[str],
        *,
        floor: int = 0,
        max_waits: int = 3,
    ) -> None:
        clock = FakeClock()
        self.sleeper = FakeSleeper(clock)
        self.fake = FakeHttpClient(script)
        self.client = RateLimitedClient(
            self.fake, TokenPool(tokens), clock, self.sleeper, floor, max_waits
        )

    def authorizations(self) -> list[str]:
        return [request.headers["authorization"] for request in self.fake.requests]


def test_authorization_header_is_set_and_original_request_is_untouched() -> None:
    rig = _Rig([_ok()], ["tok-1"])

    rig.client.send(_REQUEST)

    assert rig.authorizations() == ["Bearer tok-1"]
    assert "authorization" not in _REQUEST.headers


def test_existing_authorization_header_is_replaced_case_insensitively() -> None:
    rig = _Rig([_ok()], ["tok-1"])

    rig.client.send(_REQUEST.with_header("Authorization", "Bearer caller-supplied"))

    sent = rig.fake.requests[0].headers
    assert [name for name in sent if name.lower() == "authorization"] == ["authorization"]
    assert sent["authorization"] == "Bearer tok-1"


def test_budget_of_a_successful_response_is_recorded_on_the_token_used() -> None:
    rig = _Rig([_ok(remaining=0, reset_in=100), _ok()], ["tok-1", "tok-2"])

    rig.client.send(_REQUEST)
    rig.client.send(_REQUEST)

    assert rig.authorizations() == ["Bearer tok-1", "Bearer tok-2"]
    assert rig.sleeper.sleeps == []


def test_exhausted_token_is_swapped_without_sleeping() -> None:
    rig = _Rig([_limited(600), _ok()], ["tok-1", "tok-2"])

    response = rig.client.send(_REQUEST)

    assert response.status == 200
    assert rig.authorizations() == ["Bearer tok-1", "Bearer tok-2"]
    assert rig.sleeper.sleeps == []


def test_single_exhausted_token_sleeps_until_reset_plus_one_second_and_resends() -> None:
    rig = _Rig([_ok(remaining=0, reset_in=100), _ok()], ["t"])

    rig.client.send(_REQUEST)
    rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == [101.0]
    assert len(rig.fake.requests) == 2


def test_rate_limited_response_waits_for_reset_and_resends() -> None:
    rig = _Rig([_limited(60), _ok()], ["t"])

    response = rig.client.send(_REQUEST)

    assert response.status == 200
    assert rig.sleeper.sleeps == [61.0]


def test_limited_response_with_stale_reset_sleeps_a_minute_and_counts_as_a_wait() -> None:
    rig = _Rig([_limited(-500, status=429), _limited(-500), _ok()], ["t"], max_waits=1)

    with pytest.raises(TransientError, match="wait budget"):
        rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == [60.0]
    assert len(rig.fake.requests) == 2


def test_limited_response_with_stale_reset_resends_after_the_minute() -> None:
    rig = _Rig([_limited(-500, status=429), _ok()], ["t"])

    assert rig.client.send(_REQUEST).status == 200
    assert rig.sleeper.sleeps == [60.0]
    assert len(rig.fake.requests) == 2


def test_token_whose_reset_passed_and_was_not_limited_again_stays_usable() -> None:
    rig = _Rig([_ok(remaining=0, reset_in=-10), _ok()], ["t"])

    rig.client.send(_REQUEST)
    rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == []
    assert len(rig.fake.requests) == 2


def test_floor_keeps_a_reserve_of_requests() -> None:
    rig = _Rig([_ok(remaining=5, reset_in=100), _ok()], ["t"], floor=5)

    rig.client.send(_REQUEST)
    rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == [101.0]


def test_retry_after_sleeps_that_long_before_resend() -> None:
    secondary = json_response(
        {}, status=403, headers={**rate_headers(50, _START + 3600), "retry-after": "42"}
    )
    rig = _Rig([secondary, _ok()], ["t"])

    response = rig.client.send(_REQUEST)

    assert response.status == 200
    assert rig.sleeper.sleeps == [42.0]


def test_secondary_rate_limit_without_retry_after_backs_off_and_doubles() -> None:
    rig = _Rig([_secondary() for _ in range(6)] + [_ok()], ["t"], max_waits=10)

    assert rig.client.send(_REQUEST).status == 200
    assert rig.sleeper.sleeps == [60.0, 120.0, 240.0, 480.0, 900.0, 900.0]


def test_retry_after_takes_precedence_over_the_secondary_backoff() -> None:
    rig = _Rig([_secondary({"retry-after": "7"}), _ok()], ["t"])

    rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == [7.0]


def test_secondary_backoff_restarts_after_a_different_kind_of_limit() -> None:
    script = [_secondary(), _secondary(), _limited(1000), _secondary(), _ok()]
    rig = _Rig(script, ["t"], max_waits=10)

    rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == [60.0, 120.0, 821.0, 60.0]


def test_wait_of_exactly_the_maximum_is_allowed() -> None:
    limited = json_response({}, status=429, headers={"retry-after": "3660"})
    rig = _Rig([limited, _ok()], ["t"])

    rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == [3660.0]


def test_implausible_retry_after_raises_without_sleeping() -> None:
    limited = json_response({}, status=429, headers={"retry-after": "3661"})
    rig = _Rig([limited, _ok()], ["t"])

    with pytest.raises(TransientError, match="implausible rate limit wait"):
        rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == []


def test_implausible_wait_until_reset_raises_without_sleeping() -> None:
    rig = _Rig([_limited(7200), _ok()], ["t"])

    with pytest.raises(TransientError, match="implausible rate limit wait"):
        rig.client.send(_REQUEST)

    assert rig.sleeper.sleeps == []


def test_exceeding_max_waits_raises_transient_error() -> None:
    rig = _Rig([_limited(100 * (n + 1)) for n in range(5)], ["t"], max_waits=2)

    with pytest.raises(TransientError, match="wait budget"):
        rig.client.send(_REQUEST)

    assert len(rig.sleeper.sleeps) == 2


def test_zero_max_waits_waits_without_a_budget() -> None:
    rig = _Rig(
        [
            json_response({}, status=429, headers={"retry-after": "5"}),
            json_response({}, status=429, headers={"retry-after": "5"}),
            _ok(),
        ],
        ["t"],
        max_waits=0,
    )

    assert rig.client.send(_REQUEST).status == 200
    assert rig.sleeper.sleeps == [5.0, 5.0]


def test_search_budget_does_not_block_graphql_calls() -> None:
    rig = _Rig([_ok(remaining=29, reset_in=60, limit=30), _ok()], ["t"], floor=50)

    rig.client.send(_SEARCH)
    rig.client.send(_GRAPHQL)

    assert rig.sleeper.sleeps == []
    assert len(rig.fake.requests) == 2


def test_exhausted_search_bucket_does_not_block_graphql_or_core() -> None:
    rig = _Rig([_ok(remaining=0, reset_in=60, limit=30), _ok(), _ok()], ["t"])

    rig.client.send(_SEARCH)
    rig.client.send(_GRAPHQL)
    rig.client.send(_CORE)

    assert rig.sleeper.sleeps == []


def test_exhausted_search_bucket_blocks_the_next_search() -> None:
    rig = _Rig([_ok(remaining=0, reset_in=60, limit=30), _ok()], ["t"])

    rig.client.send(_SEARCH)
    rig.client.send(_SEARCH)

    assert rig.sleeper.sleeps == [61.0]


def test_core_and_graphql_are_separate_buckets() -> None:
    rig = _Rig([_ok(remaining=0, reset_in=60, limit=5000), _ok()], ["t"])

    rig.client.send(_CORE)
    rig.client.send(_GRAPHQL)

    assert rig.sleeper.sleeps == []


def test_floor_is_capped_for_small_buckets_end_to_end() -> None:
    rig = _Rig([_ok(remaining=3, reset_in=60, limit=30), _ok()], ["t"], floor=50)

    rig.client.send(_SEARCH)
    rig.client.send(_SEARCH)

    assert rig.sleeper.sleeps == [61.0]


def test_token_never_appears_in_error_messages_or_reprs() -> None:
    rig = _Rig([_limited(100) for _ in range(3)], ["secret-token-value"], max_waits=1)

    with pytest.raises(TransientError) as info:
        rig.client.send(_REQUEST)

    assert "secret-token-value" not in str(info.value)
    assert "secret-token-value" not in repr(rig.fake.requests[0])
    assert "secret-token-value" not in repr(rig.client)


def test_token_never_appears_in_implausible_wait_error() -> None:
    rig = _Rig([_limited(7200)], ["secret-token-value"])

    with pytest.raises(TransientError) as info:
        rig.client.send(_REQUEST)

    assert "secret-token-value" not in str(info.value)


def test_waiting_for_the_reset_does_not_hold_the_pool_lock() -> None:
    clock = FakeClock()
    pool = TokenPool(["tok-1"])
    reached_pool: list[bool] = []

    class _ProbingSleeper:
        def sleep(self, seconds: float) -> None:
            clock.advance(seconds)

            def _use_pool() -> None:
                pool.usable(0, clock.now(), "graphql")
                reached_pool.append(True)

            other = threading.Thread(target=_use_pool, daemon=True)
            other.start()
            other.join(timeout=5)

    client = RateLimitedClient(
        FakeHttpClient([_limited(600), _ok()]), pool, clock, _ProbingSleeper(), 0, 3
    )

    client.send(_REQUEST)

    assert reached_pool == [True]


def test_negative_limits_are_contract_violations() -> None:
    clock = FakeClock()
    pool = TokenPool(["t"])
    sleeper = FakeSleeper(clock)
    with pytest.raises(ContractViolation):
        RateLimitedClient(FakeHttpClient([]), pool, clock, sleeper, -1, 1)
    with pytest.raises(ContractViolation):
        RateLimitedClient(FakeHttpClient([]), pool, clock, sleeper, 0, -1)
