import os
import sqlite3
from pathlib import Path

import httpx
import pytest

from revarq.adapters.preflight.account_registry import load_account_registry
from revarq.adapters.preflight.github_account_probe import GitHubAccountProbe, token_id
from revarq.adapters.preflight.pid_lock import PidFileLock
from revarq.adapters.preflight.sqlite_persistence_check import SqlitePersistenceCheck
from revarq.adapters.preflight.system_resources import LocalSystemResources
from revarq.domain.errors import ConfigurationError, PermanentError
from revarq.domain.models.member import Member

_SECRET = "ghp_supersecret"


def test_the_lock_refuses_a_second_holder_and_frees_after_release(tmp_path: Path) -> None:
    first = PidFileLock(tmp_path)
    first.acquire()

    with pytest.raises(ConfigurationError, match="another instance"):
        PidFileLock(tmp_path).acquire()

    first.release()
    PidFileLock(tmp_path).acquire()


def test_a_lock_left_by_a_dead_process_is_taken_over(tmp_path: Path) -> None:
    (tmp_path / ".lock").write_text("999999999", encoding="utf-8")
    lock = PidFileLock(tmp_path)

    lock.acquire()

    assert (tmp_path / ".lock").read_text(encoding="utf-8") == str(os.getpid())
    lock.release()
    assert not (tmp_path / ".lock").exists()


def test_the_persistence_check_passes_on_a_real_sqlite() -> None:
    assert "WAL on" in SqlitePersistenceCheck().run()


def test_the_persistence_check_reports_a_non_wal_database(monkeypatch: pytest.MonkeyPatch) -> None:
    real = sqlite3.connect

    class _Connection(sqlite3.Connection):
        def execute(self, sql: str, *args: object) -> sqlite3.Cursor:
            if sql.startswith("PRAGMA journal_mode"):
                return real(":memory:").execute("SELECT 'delete'")
            return super().execute(sql, *args)  # type: ignore[arg-type]

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: real(*a, factory=_Connection, **k))

    with pytest.raises(PermanentError, match="not WAL"):
        SqlitePersistenceCheck().run()


def test_resources_read_the_machine(tmp_path: Path) -> None:
    resources = LocalSystemResources()
    assert resources.cpu_count() >= 1
    assert resources.free_disk_gb(tmp_path / "does" / "not" / "exist") > 0


def _transport(status: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if status != 200:
            return httpx.Response(status)
        if request.url.path == "/graphql":
            viewer = {"data": {"viewer": {"login": "ana", "databaseId": 4242}}}
            return httpx.Response(200, json=viewer)
        limits = {"resources": {"core": {"limit": 5000}, "graphql": {"limit": 5000},
                                "search": {"limit": 30}}}  # fmt: skip
        return httpx.Response(200, json=limits)

    return httpx.MockTransport(handler)


def _probe(status: int = 200) -> GitHubAccountProbe:
    client = httpx.Client(transport=_transport(status))
    return GitHubAccountProbe(
        client, [_SECRET], "https://api.github.com", "https://api.github.com/graphql"
    )


def test_the_probe_resolves_account_and_limits_without_exposing_the_token() -> None:
    identity = _probe().identify()[0]
    limits = _probe().rate_limits()[0]

    assert (identity.account_id, identity.login) == ("4242", "ana")
    assert identity.token_id == token_id(_SECRET)
    assert _SECRET not in repr(identity)
    assert (limits.graphql, limits.search, limits.core) == (5000, 30, 5000)


def test_a_rejected_token_names_only_its_id() -> None:
    with pytest.raises(ConfigurationError) as raised:
        _probe(401).identify()

    assert token_id(_SECRET) in str(raised.value)
    assert _SECRET not in str(raised.value)


def test_the_registry_maps_accounts_to_members(tmp_path: Path) -> None:
    path = tmp_path / "accounts.csv"
    path.write_text("integrante,account_id\nP1,100\n# note\nP2,200\n", encoding="utf-8")

    assert load_account_registry(path) == {"100": Member.P1, "200": Member.P2}
    assert load_account_registry(None) == {}
    assert load_account_registry(tmp_path / "missing.csv") == {}


def test_the_registry_refuses_an_account_listed_for_two_members(tmp_path: Path) -> None:
    path = tmp_path / "accounts.csv"
    path.write_text("P1,100\nP2,100\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="two members"):
        load_account_registry(path)
