"""Contadores do cliente HTTP, seguros para várias threads."""

import threading
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation

__all__ = ["HttpMetrics", "HttpMetricsSnapshot"]


def _require_non_negative(name: str, value: float) -> None:
    if value < 0:
        raise ContractViolation(f"{name} must be >= 0, got {value}")


@dataclass(frozen=True, slots=True)
class HttpMetricsSnapshot:
    """Fotografia imutável dos contadores em um instante."""

    requests: int
    network_requests: int
    retry_waits: int
    retry_wait_seconds: float
    rate_limit_waits: int
    rate_limit_wait_seconds: float

    def __post_init__(self) -> None:
        _require_non_negative("requests", self.requests)
        _require_non_negative("network_requests", self.network_requests)
        _require_non_negative("retry_waits", self.retry_waits)
        _require_non_negative("retry_wait_seconds", self.retry_wait_seconds)
        _require_non_negative("rate_limit_waits", self.rate_limit_waits)
        _require_non_negative("rate_limit_wait_seconds", self.rate_limit_wait_seconds)
        if self.network_requests > self.requests:
            raise ContractViolation(
                f"network_requests ({self.network_requests}) exceeds requests ({self.requests})"
            )

    @property
    def cache_hits(self) -> int:
        """Pedidos atendidos sem ir à rede."""
        return self.requests - self.network_requests

    def render(self) -> str:
        return (
            f"http: {self.requests} requests "
            f"({self.cache_hits} cache hits, {self.network_requests} network), "
            f"{self.retry_waits} retries ({self.retry_wait_seconds:.1f}s), "
            f"{self.rate_limit_waits} rate-limit waits ({self.rate_limit_wait_seconds:.1f}s)"
        )


class HttpMetrics:
    """Acumula contadores do cliente HTTP; uma única trava protege todos os campos."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests = 0
        self._network_requests = 0
        self._retry_waits = 0
        self._retry_wait_seconds = 0.0
        self._rate_limit_waits = 0
        self._rate_limit_wait_seconds = 0.0

    def count_request(self) -> None:
        with self._lock:
            self._requests += 1

    def count_network_request(self) -> None:
        with self._lock:
            self._network_requests += 1

    def add_retry_wait(self, seconds: float) -> None:
        _require_non_negative("seconds", seconds)
        with self._lock:
            self._retry_waits += 1
            self._retry_wait_seconds += seconds

    def add_rate_limit_wait(self, seconds: float) -> None:
        _require_non_negative("seconds", seconds)
        with self._lock:
            self._rate_limit_waits += 1
            self._rate_limit_wait_seconds += seconds

    def snapshot(self) -> HttpMetricsSnapshot:
        with self._lock:
            return HttpMetricsSnapshot(
                self._requests,
                self._network_requests,
                self._retry_waits,
                self._retry_wait_seconds,
                self._rate_limit_waits,
                self._rate_limit_wait_seconds,
            )
