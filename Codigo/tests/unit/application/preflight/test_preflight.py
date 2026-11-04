from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from revarq.application.preflight.preflight import Preflight, PreflightInputs, bots_hash
from revarq.config.preflight_config import PreflightConfig
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member
from revarq.domain.preflight.accounts import TokenIdentity
from revarq.ports.command_runner import CommandResult
from revarq.ports.preflight import RateLimits, SmokeResult


class FakeRunner:
    def __init__(self, *, dirty: bool = False, node: str = "v22.11.0") -> None:
        self.dirty = dirty
        self.node = node

    def run(
        self, args: Sequence[str], cwd: Path, timeout_seconds: float, env: object = None
    ) -> CommandResult:
        command = list(args)
        if command[1:3] == ["status", "--porcelain"]:
            return CommandResult(" M file.py\n" if self.dirty else "", "")
        if command[1:3] == ["rev-parse", "HEAD"]:
            return CommandResult("a" * 40, "")
        if command[0] == "node":
            return CommandResult(self.node, "")
        return CommandResult("tool 1.0", "")


class FakeAccounts:
    def __init__(self, identities: Sequence[TokenIdentity], limit: int = 5000) -> None:
        self._identities = tuple(identities)
        self._limit = limit

    def identify(self) -> tuple[TokenIdentity, ...]:
        return self._identities

    def rate_limits(self) -> tuple[RateLimits, ...]:
        return tuple(RateLimits(self._limit, 30, 5000) for _ in self._identities)


class FakeResources:
    def __init__(self, cpus: int = 8, disk: float = 100.0) -> None:
        self._cpus = cpus
        self._disk = disk

    def cpu_count(self) -> int:
        return self._cpus

    def free_disk_gb(self, path: Path) -> float:
        return self._disk


class FakePersistence:
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error

    def run(self) -> str:
        if self._error is not None:
            raise self._error
        return "persisted"


class FakeLock:
    def __init__(self, busy: bool = False) -> None:
        self.busy = busy
        self.acquired = 0
        self.released = 0

    def acquire(self) -> None:
        if self.busy:
            raise ConfigurationError("another instance (pid 1) holds .lock")
        self.acquired += 1

    def release(self) -> None:
        self.released += 1


class FakeSmoke:
    def __init__(self, result: SmokeResult | None = None) -> None:
        self.result = result or SmokeResult(3, 0)

    def run(self) -> SmokeResult:
        return self.result


_ME = TokenIdentity("tok1", "100", "ana")
_LOGINS = ["dependabot[bot]", "renovate[bot]"]


def _inputs(**overrides: object) -> PreflightInputs:
    base = PreflightInputs(
        config=PreflightConfig(smoke_repo="acme__tiny"),
        member=Member.P1,
        config_hash="c" * 64,
        bots_digest=bots_hash(_LOGINS),
        bots_count=len(_LOGINS),
        data_dir=Path("/data"),
        code_root=Path("/code"),
        git_executable="git",
        node_executable="node",
        uv_executable="uv",
        registry={"100": Member.P1},
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


def _preflight(  # noqa: PLR0913, PLR0917 - um colaborador por cenário
    inputs: PreflightInputs | None = None,
    runner: FakeRunner | None = None,
    accounts: FakeAccounts | None = None,
    resources: FakeResources | None = None,
    persistence: FakePersistence | None = None,
    lock: FakeLock | None = None,
    smoke: FakeSmoke | None = None,
) -> Preflight:
    return Preflight(
        inputs or _inputs(),
        runner or FakeRunner(),
        accounts or FakeAccounts([_ME]),
        resources or FakeResources(),
        persistence or FakePersistence(),
        lock or FakeLock(),
        smoke or FakeSmoke(),
    )


def _failed(preflight: Preflight) -> dict[str, str]:
    return {r.name: r.detail for r in preflight.run().failures()}


def test_everything_in_order_passes_with_exit_code_zero() -> None:
    report = _preflight().run()

    assert report.passed
    assert report.exit_code == 0
    assert "preflight passed" in report.render()


def test_the_lock_is_held_during_the_checks_and_released_after() -> None:
    lock = FakeLock()
    _preflight(lock=lock).run()
    assert (lock.acquired, lock.released) == (1, 1)


def test_a_second_instance_aborts_with_code_two() -> None:
    lock = FakeLock(busy=True)
    report = _preflight(lock=lock).run()

    assert report.exit_code == 2
    assert "data dir lock" in {r.name for r in report.failures()}
    assert lock.released == 0  # a trava não era nossa


def test_a_dirty_git_tree_fails() -> None:
    assert "not clean" in _failed(_preflight(runner=FakeRunner(dirty=True)))["code"]


def test_the_wrong_node_major_fails() -> None:
    assert "major 22" in _failed(_preflight(runner=FakeRunner(node="v20.1.0")))["tools"]


def test_a_changed_config_hash_fails_against_the_frozen_one() -> None:
    config = PreflightConfig(smoke_repo="acme__tiny", expected_config_hash="f" * 64)
    assert "differs" in _failed(_preflight(_inputs(config=config)))["configuration"]


def test_an_account_owned_by_another_member_fails() -> None:
    inputs = _inputs(registry={"100": Member.P2})
    assert "belongs to P2" in _failed(_preflight(inputs))["accounts"]


def test_an_account_missing_from_the_registry_fails_with_the_line_to_add() -> None:
    inputs = _inputs(registry={"999": Member.P2})

    assert "add the line(s): P1,100" in _failed(_preflight(inputs))["accounts"]


def test_without_a_usable_registry_the_accounts_check_fails_instead_of_passing() -> None:
    problem = "preflight.accounts_registry is not configured"

    failed = _failed(_preflight(_inputs(registry={}, registry_problem=problem)))

    assert failed["accounts"] == problem


def test_tokens_of_one_account_pass_but_are_reported_as_shared_quota() -> None:
    twin = TokenIdentity("tok2", "100", "ana")
    report = _preflight(accounts=FakeAccounts([_ME, twin])).run()
    accounts = next(r for r in report.results if r.name == "accounts")

    assert accounts.passed
    assert "shared quota" in accounts.detail
    assert "1 distinct" in accounts.detail


def test_a_zero_rate_limit_fails() -> None:
    assert (
        "zero rate limit"
        in _failed(_preflight(accounts=FakeAccounts([_ME], limit=0)))["rate limits"]
    )


def test_the_bots_hash_must_match_the_frozen_one() -> None:
    config = PreflightConfig(smoke_repo="acme__tiny", expected_bots_hash="0" * 64)
    assert "differs" in _failed(_preflight(_inputs(config=config)))["bots list"]
    assert "empty" in _failed(_preflight(_inputs(bots_count=0)))["bots list"]


def test_bots_hash_ignores_case_order_and_repeats() -> None:
    assert bots_hash(["B[bot]", "a[bot]"]) == bots_hash(["A[BOT]", "b[bot]", "b[bot]"])


@pytest.mark.parametrize(
    ("resources", "message"),
    [(FakeResources(cpus=2), "2 cpu"), (FakeResources(disk=5.0), "5.0 GB")],
)
def test_too_few_cores_or_too_little_disk_fails(resources: FakeResources, message: str) -> None:
    assert message in _failed(_preflight(resources=resources))["resources"]


def test_the_smoke_test_needs_persisted_items_and_zero_discards() -> None:
    assert "nothing" in _failed(_preflight(smoke=FakeSmoke(SmokeResult(0, 0))))["smoke test"]
    assert "discarded 2" in _failed(_preflight(smoke=FakeSmoke(SmokeResult(5, 2))))["smoke test"]


def test_the_smoke_test_needs_a_configured_repository() -> None:
    inputs = _inputs(config=PreflightConfig())
    assert "not configured" in _failed(_preflight(inputs))["smoke test"]


def test_a_persistence_failure_is_reported_not_raised() -> None:
    error = ConfigurationError("wal is off")
    assert _failed(_preflight(persistence=FakePersistence(error)))["persistence"] == "wal is off"


def test_every_check_runs_even_after_a_failure() -> None:
    report = _preflight(runner=FakeRunner(dirty=True), resources=FakeResources(cpus=1)).run()

    assert {r.name for r in report.failures()} == {"code", "resources"}
    assert len(report.results) == 11
