import threading
from pathlib import Path

import pytest

from revarq.adapters.vcs.git.network_gate import NetworkGate
from revarq.adapters.vcs.git.resilient_checkout import ResilientCheckout
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from tests.fakes.fake_clock import FakeClock, FakeSleeper

_RESET = PermanentError("git exited with 128: kex_exchange_identification: Connection reset")
_NOT_FOUND = PermanentError("git exited with 128: remote: Repository not found.")
_WAIT = 10.0


def _gate(sleeper: FakeSleeper, *, concurrency: int = 2, attempts: int = 3) -> NetworkGate:
    return NetworkGate(sleeper, concurrency=concurrency, max_attempts=attempts, jitter=lambda: 1.0)


def test_returns_the_value_of_the_operation() -> None:
    assert _gate(FakeSleeper(FakeClock())).run(lambda: 42) == 42


def test_transient_failures_are_retried_with_backoff() -> None:
    sleeper = FakeSleeper(FakeClock())
    failures = [_RESET, _RESET]

    def operation() -> str:
        if failures:
            raise failures.pop(0)
        return "ok"

    assert _gate(sleeper).run(operation) == "ok"
    assert sleeper.sleeps == [1.0, 2.0]


def test_permanent_failures_are_not_retried() -> None:
    calls = 0

    def operation() -> None:
        nonlocal calls
        calls += 1
        raise _NOT_FOUND

    with pytest.raises(PermanentError):
        _gate(FakeSleeper(FakeClock())).run(operation)

    assert calls == 1


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"concurrency": 0, "max_attempts": 1}, "concurrency must be >= 1"),
        ({"concurrency": 1, "max_attempts": 0}, "max_attempts must be >= 1"),
        ({"concurrency": 1, "max_attempts": 1, "base_delay": -1.0}, "base_delay and max_delay"),
    ],
)
def test_invalid_limits_are_rejected(kwargs: dict[str, float], message: str) -> None:
    with pytest.raises(ContractViolation, match=message):
        NetworkGate(FakeSleeper(FakeClock()), **kwargs)  # type: ignore[arg-type]


def test_the_gate_limits_concurrent_operations() -> None:
    gate = _gate(FakeSleeper(FakeClock()), concurrency=1)
    first_inside = threading.Event()
    release = threading.Event()
    order: list[str] = []

    def first() -> None:
        order.append("first-in")
        first_inside.set()
        assert release.wait(_WAIT)
        order.append("first-out")

    def second() -> None:
        order.append("second-in")

    one = threading.Thread(target=gate.run, args=(first,), daemon=True)
    one.start()
    assert first_inside.wait(_WAIT)
    two = threading.Thread(target=gate.run, args=(second,), daemon=True)
    two.start()
    assert order == ["first-in"]
    release.set()
    one.join(_WAIT)
    two.join(_WAIT)

    assert order == ["first-in", "first-out", "second-in"]


class _Inner:
    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        return Path("/work")

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return ()


def test_resilient_checkout_exposes_the_gate_it_uses() -> None:
    checkout = ResilientCheckout(
        _Inner(), FakeSleeper(FakeClock()), concurrency=1, max_attempts=2, jitter=lambda: 1.0
    )

    assert isinstance(checkout.network, NetworkGate)
