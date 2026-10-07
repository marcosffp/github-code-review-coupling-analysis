import threading

import pytest

from revarq.adapters.github.http.http_metrics import HttpMetrics, HttpMetricsSnapshot
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.adapters.github.http.metered_client import MeteredClient
from revarq.adapters.system.metered_sleeper import MeteredSleeper
from revarq.domain.errors import ContractViolation

_THREADS = 8
_INCREMENTS = 1000


def test_new_metrics_start_at_zero() -> None:
    snapshot = HttpMetrics().snapshot()

    assert snapshot == HttpMetricsSnapshot(0, 0, 0, 0.0, 0, 0.0)
    assert snapshot.cache_hits == 0


def test_counters_accumulate() -> None:
    metrics = HttpMetrics()
    metrics.count_request()
    metrics.count_request()
    metrics.count_network_request()
    metrics.add_retry_wait(1.5)
    metrics.add_retry_wait(2.5)
    metrics.add_rate_limit_wait(60.0)

    assert metrics.snapshot() == HttpMetricsSnapshot(2, 1, 2, 4.0, 1, 60.0)


def test_cache_hits_are_requests_minus_network_requests() -> None:
    snapshot = HttpMetricsSnapshot(10, 4, 0, 0.0, 0, 0.0)

    assert snapshot.cache_hits == 6


def test_render_summarizes_every_counter() -> None:
    snapshot = HttpMetricsSnapshot(1234, 334, 3, 12.0, 2, 3600.0)

    assert snapshot.render() == (
        "http: 1234 requests (900 cache hits, 334 network), "
        "3 retries (12.0s), 2 rate-limit waits (3600.0s)"
    )


def test_snapshot_is_detached_from_later_updates() -> None:
    metrics = HttpMetrics()
    before = metrics.snapshot()

    metrics.count_request()

    assert before.requests == 0
    assert metrics.snapshot().requests == 1


def test_counters_are_exact_under_concurrent_increments() -> None:
    metrics = HttpMetrics()
    barrier = threading.Barrier(_THREADS, timeout=5)

    def _hammer() -> None:
        barrier.wait()
        for _ in range(_INCREMENTS):
            metrics.count_request()
            metrics.count_network_request()
            metrics.add_retry_wait(1.0)
            metrics.add_rate_limit_wait(2.0)

    threads = [threading.Thread(target=_hammer) for _ in range(_THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    total = _THREADS * _INCREMENTS
    assert metrics.snapshot() == HttpMetricsSnapshot(
        total, total, total, float(total), total, float(2 * total)
    )


@pytest.mark.parametrize("seconds", [-0.1, -1.0])
def test_negative_waits_are_rejected(seconds: float) -> None:
    metrics = HttpMetrics()

    with pytest.raises(ContractViolation):
        metrics.add_retry_wait(seconds)
    with pytest.raises(ContractViolation):
        metrics.add_rate_limit_wait(seconds)
    assert metrics.snapshot() == HttpMetricsSnapshot(0, 0, 0, 0.0, 0, 0.0)


@pytest.mark.parametrize(
    "fields",
    [
        (-1, 0, 0, 0.0, 0, 0.0),
        (0, -1, 0, 0.0, 0, 0.0),
        (0, 0, -1, 0.0, 0, 0.0),
        (0, 0, 0, -1.0, 0, 0.0),
        (0, 0, 0, 0.0, -1, 0.0),
        (0, 0, 0, 0.0, 0, -1.0),
        (1, 2, 0, 0.0, 0, 0.0),
    ],
)
def test_snapshot_rejects_inconsistent_values(
    fields: tuple[int, int, int, float, int, float],
) -> None:
    with pytest.raises(ContractViolation):
        HttpMetricsSnapshot(*fields)


class _StubClient:
    def __init__(self) -> None:
        self.requests: list[HttpRequest] = []

    def send(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        return HttpResponse(status=200, headers={}, body=b"{}")


def test_metered_client_counts_and_delegates() -> None:
    inner = _StubClient()
    calls: list[str] = []
    client = MeteredClient(inner, lambda: calls.append("hit"))
    request = HttpRequest(method="GET", url="https://api.github.com/x", scope="s")

    response = client.send(request)
    client.send(request)

    assert response.status == 200
    assert inner.requests == [request, request]
    assert calls == ["hit", "hit"]


def test_metered_client_counts_before_delegating() -> None:
    order: list[str] = []

    class _Inner:
        def send(self, request: HttpRequest) -> HttpResponse:
            order.append("send")
            return HttpResponse(status=200, headers={}, body=b"{}")

    client = MeteredClient(_Inner(), lambda: order.append("count"))
    client.send(HttpRequest(method="GET", url="https://api.github.com/x", scope="s"))

    assert order == ["count", "send"]


def test_metered_client_counts_failed_requests_too() -> None:
    class _Failing:
        def send(self, request: HttpRequest) -> HttpResponse:
            raise OSError("down")

    counted: list[int] = []
    client = MeteredClient(_Failing(), lambda: counted.append(1))

    with pytest.raises(OSError, match="down"):
        client.send(HttpRequest(method="GET", url="https://api.github.com/x", scope="s"))

    assert counted == [1]


def test_metered_sleeper_delegates_and_reports_requested_seconds() -> None:
    slept: list[float] = []
    reported: list[float] = []

    class _Sleeper:
        def sleep(self, seconds: float) -> None:
            slept.append(seconds)

    sleeper = MeteredSleeper(_Sleeper(), reported.append)

    sleeper.sleep(2.5)
    sleeper.sleep(1.0)

    assert slept == [2.5, 1.0]
    assert reported == [2.5, 1.0]
