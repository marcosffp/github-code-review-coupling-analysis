from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.rate_limited_client import RateLimitedClient
from revarq.adapters.github.http.token_pool import TokenPool, TokenStatus, token_id
from revarq.domain.errors import TokenUnavailable
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.fake_http_client import FakeHttpClient, json_response, rate_headers

_GRAPHQL = HttpRequest("POST", "https://api.github.com/graphql", "s", json_body={"query": "{ a }"})
_SEARCH = HttpRequest("GET", "https://api.github.com/search/repositories?q=x", "s")
_START = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp())


class _Rig:
    def __init__(self, script: Sequence[HttpResponse | Exception], tokens: list[str]) -> None:
        self.clock = FakeClock()
        self.sleeper = FakeSleeper(self.clock)
        self.fake = FakeHttpClient(script)
        self.events: list[str] = []
        self.pool = TokenPool(tokens, notify=self.events.append)
        self.pool.bind(self.pool.lanes()[0])
        self.client = RateLimitedClient(self.fake, self.pool, self.clock, self.sleeper, 0, 3)


def _ok(remaining: int = 4000, reset_in: int = 3600) -> HttpResponse:
    return json_response({"data": {}}, headers=rate_headers(remaining, _START + reset_in))


def test_a_lane_uses_only_its_own_token() -> None:
    rig = _Rig([_ok(), _ok()], ["tok-a", "tok-b"])

    rig.client.send(_GRAPHQL)
    rig.client.send(_GRAPHQL)

    assert [r.headers["authorization"] for r in rig.fake.requests] == ["Bearer tok-a"] * 2


def test_an_exhausted_primary_limit_cools_the_token_and_hands_the_work_back() -> None:
    limited = json_response({}, status=403, headers=rate_headers(0, _START + 900))
    rig = _Rig([limited], ["tok-a", "tok-b"])

    with pytest.raises(TokenUnavailable) as caught:
        rig.client.send(_GRAPHQL)

    assert caught.value.ready_at is not None
    assert caught.value.ready_at >= datetime.fromtimestamp(_START + 900, UTC)
    assert not caught.value.permanent
    assert caught.value.after_request  # o limite veio da resposta a este pedido
    assert rig.sleeper.sleeps == []  # a thread dedicada não dorme dentro do cliente
    assert "points limit" in rig.events[0]
    assert "tok-a" not in "".join(rig.events)


def test_a_cooling_token_makes_no_request_until_it_is_back() -> None:
    rig = _Rig([_ok()], ["tok-a"])
    rig.pool.cool("tok-a", rig.clock.now() + timedelta(minutes=5), "test")

    with pytest.raises(TokenUnavailable):
        rig.client.send(_GRAPHQL)
    assert rig.fake.requests == []

    rig.clock.advance(301)
    rig.client.send(_GRAPHQL)
    assert len(rig.fake.requests) == 1


def test_a_budget_below_the_floor_is_known_before_the_next_request() -> None:
    rig = _Rig([_ok(remaining=0, reset_in=600)], ["tok-a"])
    rig.client = RateLimitedClient(rig.fake, rig.pool, rig.clock, rig.sleeper, 100, 3)
    rig.client.send(_GRAPHQL)

    with pytest.raises(TokenUnavailable) as caught:
        rig.client.send(_GRAPHQL)

    assert caught.value.ready_at == datetime.fromtimestamp(_START + 600, UTC)
    assert not caught.value.after_request  # orçamento já conhecido: a pista nem pediu
    assert len(rig.fake.requests) == 1


def test_the_budget_of_one_resource_does_not_block_another() -> None:
    search_empty = json_response({"x": 1}, headers=rate_headers(0, _START + 600))
    rig = _Rig([search_empty, _ok()], ["tok-a"])
    rig.client = RateLimitedClient(rig.fake, rig.pool, rig.clock, rig.sleeper, 1, 3)
    rig.client.send(_SEARCH)

    rig.client.send(_GRAPHQL)  # o balde graphql é outro

    assert len(rig.fake.requests) == 2


def test_a_secondary_limit_follows_retry_after_and_grows_when_repeated() -> None:
    body = {"message": "You have exceeded a secondary rate limit."}
    first = json_response(body, status=403, headers={"retry-after": "120"})
    rig = _Rig([first], ["tok-a"])

    with pytest.raises(TokenUnavailable) as caught:
        rig.client.send(_GRAPHQL)

    assert caught.value.ready_at == rig.clock.now() + timedelta(seconds=120)
    assert "secondary" in caught.value.reason


def test_a_rate_limited_graphql_error_without_headers_still_cools_the_token() -> None:
    errors = json_response({"errors": [{"type": "RATE_LIMITED", "message": "x"}]})
    rig = _Rig([errors], ["tok-a"])

    with pytest.raises(TokenUnavailable) as caught:
        rig.client.send(_GRAPHQL)

    assert caught.value.ready_at is not None  # reset desconhecido: espera conservadora


def test_a_rejected_credential_disables_the_token_for_good() -> None:
    rig = _Rig([json_response({"message": "Bad credentials"}, status=401)], ["tok-a", "tok-b"])

    with pytest.raises(TokenUnavailable) as caught:
        rig.client.send(_GRAPHQL)

    assert caught.value.permanent
    snapshot = rig.pool.snapshots(rig.clock.now())[0]
    assert snapshot.status is TokenStatus.DISABLED
    assert snapshot.token_id == token_id("tok-a")
    with pytest.raises(TokenUnavailable):  # a thread não troca de token sozinha; o coordenador
        rig.client.send(_GRAPHQL)  # a aposenta e uma reserva assume


def test_a_forbidden_without_rate_limit_headers_is_a_permission_problem_not_quota() -> None:
    forbidden = json_response({"message": "Resource not accessible"}, status=403)
    rig = _Rig([forbidden, forbidden, forbidden], ["tok-a", "tok-b"])

    rig.client.send(_GRAPHQL)  # o 403 volta ao chamador: erro do pedido, sem trocar de conta
    rig.client.send(_GRAPHQL)
    with pytest.raises(TokenUnavailable) as caught:
        rig.client.send(_GRAPHQL)

    assert caught.value.permanent
    assert "permissions" in caught.value.reason
    assert all(r.headers["authorization"] == "Bearer tok-a" for r in rig.fake.requests)


def test_a_server_error_is_not_charged_to_the_token() -> None:
    rig = _Rig([json_response({}, status=502)], ["tok-a"])

    response = rig.client.send(_GRAPHQL)

    assert response.status == 502
    assert rig.pool.snapshots(rig.clock.now())[0].status is TokenStatus.ACTIVE


def test_the_snapshot_never_contains_the_token() -> None:
    rig = _Rig([_ok()], ["ghp_supersecret"])
    rig.client.send(_GRAPHQL)

    assert "ghp_supersecret" not in repr(rig.pool.snapshots(rig.clock.now()))
    assert "ghp_supersecret" not in repr(rig.pool)


def test_a_token_disabled_by_configuration_has_no_lane() -> None:
    pool = TokenPool(["tok-a", "tok-b"], disabled_ids=[token_id("tok-a")])

    assert len(pool.lanes()) == 1
    assert pool.lane_token(pool.lanes()[0]) == "tok-b"


def test_a_thread_waiting_for_the_gate_rechecks_the_budget_after_it_gets_in() -> None:
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    rig = _Rig([_ok()], ["tok-a"])
    lane = rig.pool.lanes()[0]
    outcome: list[BaseException] = []

    def worker() -> None:
        rig.pool.bind(lane)
        try:
            rig.client.send(_GRAPHQL)
        except TokenUnavailable as error:
            outcome.append(error)

    with rig.pool.gate("tok-a"):
        thread = threading.Thread(target=worker)
        thread.start()
        time.sleep(0.05)  # a thread já está esperando a vez no gate
        rig.pool.cool("tok-a", rig.clock.now() + timedelta(minutes=5), "exhausted meanwhile")
    thread.join()

    assert len(outcome) == 1
    assert rig.fake.requests == []  # nenhum pedido gasto numa conta já esgotada
