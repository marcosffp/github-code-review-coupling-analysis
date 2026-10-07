import threading
from pathlib import Path

import pytest

from revarq.adapters.vcs.git.resilient_checkout import ResilientCheckout
from revarq.domain.errors import ConfigurationError, ContractViolation, PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.repository_checkout import RepositoryCheckout
from tests.fakes.fake_clock import FakeClock, FakeSleeper

_REPO = RepoId("acme", "widgets")
_SHA = Sha("a" * 40)
_RESET = PermanentError("git exited with 128: kex_exchange_identification: Connection reset")
_NOT_FOUND = PermanentError("git exited with 128: remote: Repository not found.")
_WAIT = 10.0


class _ScriptedCheckout:
    """Falha com os erros do roteiro, na ordem, e depois devolve a pasta."""

    def __init__(self, failures: list[Exception]) -> None:
        self._failures = list(failures)
        self.calls = 0

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        self.calls += 1
        if self._failures:
            raise self._failures.pop(0)
        return Path("/work") / repo.value

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return ("a.py",)


class _BlockingCheckout:
    """Registra quantas threads estão dentro de ``checkout`` e o pico."""

    def __init__(self, entered: threading.Barrier | None, release: threading.Event) -> None:
        self._entered = entered
        self._release = release
        self._lock = threading.Lock()
        self.inside = 0
        self.peak = 0
        self.inside_when_tracked: list[int] = []

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        with self._lock:
            self.inside += 1
            self.peak = max(self.peak, self.inside)
        try:
            # Só a primeira leva passa pela barreira: as demais só entram depois do release.
            if self._entered is not None and not self._release.is_set():
                self._entered.wait(timeout=_WAIT)
            assert self._release.wait(timeout=_WAIT)
        finally:
            with self._lock:
                self.inside -= 1
        return Path("/work") / repo.value

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        with self._lock:
            self.inside_when_tracked.append(self.inside)
        return ()


def _sleeper() -> FakeSleeper:
    return FakeSleeper(FakeClock())


def _build(
    inner: RepositoryCheckout,
    sleeper: FakeSleeper,
    *,
    concurrency: int = 2,
    attempts: int = 3,
) -> ResilientCheckout:
    return ResilientCheckout(
        inner, sleeper, concurrency=concurrency, max_attempts=attempts, jitter=lambda: 1.0
    )


def _start(checkout: ResilientCheckout, count: int) -> list[threading.Thread]:
    threads = [
        threading.Thread(target=checkout.checkout, args=(_REPO, _SHA), daemon=True)
        for _ in range(count)
    ]
    for thread in threads:
        thread.start()
    return threads


def _join(threads: list[threading.Thread]) -> None:
    for thread in threads:
        thread.join(timeout=_WAIT)
    assert not any(thread.is_alive() for thread in threads)


def test_success_on_the_first_attempt_does_not_sleep() -> None:
    inner = _ScriptedCheckout([])
    sleeper = _sleeper()

    assert _build(inner, sleeper).checkout(_REPO, _SHA) == Path("/work/acme__widgets")
    assert inner.calls == 1
    assert sleeper.sleeps == []


def test_succeeds_after_two_transient_failures_with_exponential_backoff() -> None:
    inner = _ScriptedCheckout([_RESET, _RESET])
    sleeper = _sleeper()

    result = _build(inner, sleeper).checkout(_REPO, _SHA)

    assert result == Path("/work/acme__widgets")
    assert inner.calls == 3
    assert sleeper.sleeps == [1.0, 2.0]


def test_permanent_error_is_not_retried() -> None:
    inner = _ScriptedCheckout([_NOT_FOUND])
    sleeper = _sleeper()

    with pytest.raises(PermanentError) as caught:
        _build(inner, sleeper).checkout(_REPO, _SHA)

    assert caught.value is _NOT_FOUND
    assert inner.calls == 1
    assert sleeper.sleeps == []


def test_other_exceptions_are_not_retried() -> None:
    error = ConfigurationError("executable not found: git")
    inner = _ScriptedCheckout([error])

    with pytest.raises(ConfigurationError) as caught:
        _build(inner, _sleeper()).checkout(_REPO, _SHA)

    assert caught.value is error
    assert inner.calls == 1


def test_exhausted_attempts_reraise_the_last_error_unchanged() -> None:
    last = PermanentError("git exited with 128: fatal: early EOF")
    inner = _ScriptedCheckout([_RESET, last, _RESET, _RESET])
    sleeper = _sleeper()

    with pytest.raises(PermanentError) as caught:
        _build(inner, sleeper, attempts=2).checkout(_REPO, _SHA)

    assert caught.value is last
    assert inner.calls == 2
    assert sleeper.sleeps == [1.0]


def test_a_single_attempt_means_no_retry() -> None:
    inner = _ScriptedCheckout([_RESET])
    sleeper = _sleeper()

    with pytest.raises(PermanentError):
        _build(inner, sleeper, attempts=1).checkout(_REPO, _SHA)

    assert inner.calls == 1
    assert sleeper.sleeps == []


def test_backoff_is_capped_and_scaled_by_the_jitter() -> None:
    inner = _ScriptedCheckout([_RESET] * 5)
    sleeper = _sleeper()
    checkout = ResilientCheckout(
        inner,
        sleeper,
        concurrency=1,
        max_attempts=6,
        base_delay=10.0,
        max_delay=30.0,
        jitter=lambda: 0.0,
    )

    checkout.checkout(_REPO, _SHA)

    # 10, 20, 30 (teto), 30, 30, cada um multiplicado por 0,5.
    assert sleeper.sleeps == [5.0, 10.0, 15.0, 15.0, 15.0]


def test_tracked_files_is_delegated_unchanged() -> None:
    checkout = _build(_ScriptedCheckout([]), _sleeper())

    assert checkout.tracked_files(Path("/work/x")) == ("a.py",)


def test_tracked_files_runs_while_the_gate_is_full() -> None:
    entered = threading.Barrier(3, timeout=_WAIT)  # duas threads mais este teste
    release = threading.Event()
    inner = _BlockingCheckout(entered, release)
    checkout = _build(inner, _sleeper(), concurrency=2)
    threads = _start(checkout, 2)
    entered.wait()

    assert checkout.tracked_files(Path("/work/x")) == ()
    assert inner.inside_when_tracked == [2]

    release.set()
    _join(threads)


def test_gate_admits_exactly_the_limit_and_never_more() -> None:
    limit = 2
    entered = threading.Barrier(limit + 1, timeout=_WAIT)  # as admitidas mais este teste
    release = threading.Event()
    inner = _BlockingCheckout(entered, release)
    checkout = _build(inner, _sleeper(), concurrency=limit)
    threads = _start(checkout, 4)

    entered.wait()  # só passa quando duas threads estão dentro ao mesmo tempo
    assert inner.inside == limit
    release.set()
    _join(threads)

    assert inner.peak == limit
    assert inner.inside == 0


def test_the_gate_is_released_when_checkout_fails() -> None:
    inner = _ScriptedCheckout([_NOT_FOUND, _NOT_FOUND])
    checkout = _build(inner, _sleeper(), concurrency=1)

    for _ in range(2):
        with pytest.raises(PermanentError):
            checkout.checkout(_REPO, _SHA)

    assert checkout.checkout(_REPO, _SHA) == Path("/work/acme__widgets")


def test_the_gate_is_free_while_waiting_to_retry() -> None:
    class _ProbeSleeper:
        """Durante a espera, outra thread precisa conseguir passar pelo portão."""

        def __init__(self) -> None:
            self.other_finished = False
            self.checkout: ResilientCheckout | None = None

        def sleep(self, seconds: float) -> None:
            assert self.checkout is not None
            other = threading.Thread(target=self.checkout.checkout, args=(_REPO, _SHA))
            other.start()
            other.join(timeout=_WAIT)
            self.other_finished = not other.is_alive()

    probe = _ProbeSleeper()
    checkout = ResilientCheckout(
        _ScriptedCheckout([_RESET]), probe, concurrency=1, max_attempts=2, jitter=lambda: 1.0
    )
    probe.checkout = checkout

    checkout.checkout(_REPO, _SHA)

    assert probe.other_finished


@pytest.mark.parametrize(("concurrency", "attempts"), [(0, 3), (-1, 3), (2, 0)])
def test_invalid_limits_are_rejected(concurrency: int, attempts: int) -> None:
    with pytest.raises(ContractViolation):
        _build(_ScriptedCheckout([]), _sleeper(), concurrency=concurrency, attempts=attempts)
