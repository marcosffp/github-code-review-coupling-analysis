"""Preflight (documento v1.3, seção 9.1): a única verificação antes da coleta.

Técnica e obrigatória. Não calibra limiar, não mede taxa de aprovação e não grava nada no
conjunto de dados; o teste de fumaça e a validação da persistência rodam em bancos temporários.
Cada verificação roda mesmo que outra tenha falhado, para o relatório mostrar tudo de uma vez.
"""

import hashlib
import platform
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from revarq.domain.errors import RevarqError
from revarq.domain.models.member import Member
from revarq.domain.preflight.accounts import account_conflicts, shared_accounts
from revarq.domain.preflight.report import CheckResult, PreflightReport
from revarq.domain.preflight.settings import PreflightSettings
from revarq.ports.command_runner import CommandRunner
from revarq.ports.preflight import (
    AccountProbe,
    DataDirLock,
    PersistenceCheck,
    SmokeTest,
    SystemResources,
)

__all__ = ["Preflight", "PreflightInputs", "bots_hash"]

_TIMEOUT_SECONDS: Final = 15.0
_MAJOR: Final = re.compile(r"v?(\d+)")
_SUPPORTED_PYTHON: Final = (3, 12)


@dataclass(frozen=True, slots=True)
class PreflightInputs:
    """O que o Preflight confere: a configuração congelada e o ambiente da execução."""

    config: PreflightSettings
    member: Member
    config_hash: str
    bots_digest: str
    bots_count: int
    data_dir: Path
    code_root: Path
    git_executable: str
    node_executable: str
    uv_executable: str
    registry: Mapping[str, Member]
    registry_problem: str | None = None


def bots_hash(logins: Sequence[str]) -> str:
    """SHA-256 da lista de bots e agentes, sem diferenciar maiúsculas nem ordem."""
    canonical = "\n".join(sorted({login.lower() for login in logins}))
    return hashlib.sha256(canonical.encode()).hexdigest()


class Preflight:
    def __init__(  # noqa: PLR0913, PLR0917 - cada porta é uma dependência distinta
        self,
        inputs: PreflightInputs,
        runner: CommandRunner,
        accounts: AccountProbe,
        resources: SystemResources,
        persistence: PersistenceCheck,
        lock: DataDirLock,
        smoke: SmokeTest,
    ) -> None:
        self._in = inputs
        self._runner = runner
        self._accounts = accounts
        self._resources = resources
        self._persistence = persistence
        self._lock = lock
        self._smoke = smoke

    def run(self) -> PreflightReport:
        results: list[CheckResult] = []
        locked = self._check(results, "data dir lock", self._check_lock)
        checks: tuple[tuple[str, Callable[[], str]], ...] = (
            ("configuration", self._check_configuration),
            ("code", self._check_code),
            ("tools", self._check_tools),
            ("accounts", self._check_accounts),
            ("rate limits", self._check_rate_limits),
            ("bots list", self._check_bots),
            ("resources", self._check_resources),
            ("persistence", self._persistence.run),
            ("smoke test", self._check_smoke),
            ("optional capabilities", self._check_capabilities),
        )
        for name, check in checks:
            self._check(results, name, check)
        if locked:
            self._lock.release()
        return PreflightReport(tuple(results))

    def _check(self, results: list[CheckResult], name: str, check: Callable[[], str]) -> bool:
        try:
            detail = check()
        except (RevarqError, OSError, ValueError) as error:
            results.append(CheckResult(name, False, str(error) or type(error).__name__))
            return False
        results.append(CheckResult(name, True, detail))
        return True

    def _check_lock(self) -> str:
        self._lock.acquire()
        return f"exclusive lock on {self._in.data_dir}"

    def _check_configuration(self) -> str:
        expected = self._in.config.expected_config_hash
        actual = self._in.config_hash
        if expected is not None and expected != actual:
            raise ValueError(f"config hash {actual[:12]} differs from the frozen {expected[:12]}")
        state = "matches the frozen hash" if expected else "no frozen hash configured"
        return f"sha256 {actual[:12]} ({state})"

    def _check_code(self) -> str:
        dirty = self._git("status", "--porcelain")
        if dirty:
            raise ValueError(f"git tree is not clean ({len(dirty.splitlines())} changes)")
        return f"clean tree at {self._git('rev-parse', 'HEAD')[:12]}"

    def _check_tools(self) -> str:
        git = self._run([self._in.git_executable, "--version"])
        node = self._run([self._in.node_executable, "--version"])
        uv = self._run([self._in.uv_executable, "--version"])
        major = _major(node)
        if major != self._in.config.required_node_major:
            raise ValueError(
                f"node {node} found, major {self._in.config.required_node_major} required"
            )
        python = platform.python_version_tuple()
        if (int(python[0]), int(python[1])) != _SUPPORTED_PYTHON:
            raise ValueError(f"python {platform.python_version()} found, 3.12 required")
        return f"{git}; node {node}; {uv}; python {platform.python_version()}"

    def _check_accounts(self) -> str:
        identities = self._accounts.identify()
        if not identities:
            raise ValueError("no token resolved to an account")
        if self._in.registry_problem is not None:
            # sem o registro compartilhado, "a mesma conta em dois integrantes" não é verificável
            raise ValueError(self._in.registry_problem)
        conflicts = account_conflicts(identities, self._in.registry, self._in.member)
        if conflicts:
            raise ValueError("; ".join(conflicts))
        missing = sorted(
            {i.account_id for i in identities if i.account_id not in self._in.registry}
        )
        if missing:
            lines = ", ".join(f"{self._in.member.value},{account}" for account in missing)
            raise ValueError(f"account(s) not in the registry, add the line(s): {lines}")
        shared = shared_accounts(identities)
        notes = f"; shared quota: {len(shared)} account(s) with several tokens" if shared else ""
        accounts = sorted({identity.account_id for identity in identities})
        return f"{len(identities)} token(s), {len(accounts)} distinct account(s){notes}"

    def _check_rate_limits(self) -> str:
        limits = self._accounts.rate_limits()
        if not limits or any(min(item.graphql, item.search, item.core) <= 0 for item in limits):
            raise ValueError("a token reports a zero rate limit")
        first = limits[0]
        return f"graphql {first.graphql}/h, search {first.search}/min, core {first.core}/h"

    def _check_bots(self) -> str:
        expected = self._in.config.expected_bots_hash
        actual = self._in.bots_digest
        if self._in.bots_count == 0:
            raise ValueError("the bots and agents list is empty")
        if expected is not None and expected != actual:
            raise ValueError(f"bots hash {actual[:12]} differs from the frozen {expected[:12]}")
        return f"{self._in.bots_count} login(s), sha256 {actual[:12]}"

    def _check_resources(self) -> str:
        wanted = self._in.config
        cpus = self._resources.cpu_count()
        disk = self._resources.free_disk_gb(self._in.data_dir)
        if cpus < wanted.min_cpu_count:
            raise ValueError(f"{cpus} cpu(s), at least {wanted.min_cpu_count} required")
        if disk < wanted.min_free_disk_gb:
            raise ValueError(f"{disk:.1f} GB free, at least {wanted.min_free_disk_gb} required")
        return f"{cpus} cpu(s), {disk:.1f} GB free"

    def _check_smoke(self) -> str:
        if self._in.config.smoke_repo is None:
            raise ValueError("preflight.smoke_repo is not configured")
        result = self._smoke.run()
        if result.persisted <= 0:
            raise ValueError("the smoke test persisted nothing")
        if result.discarded > 0:
            raise ValueError(f"the smoke test discarded {result.discarded} item(s)")
        return f"{self._in.config.smoke_repo}: {result.persisted} persisted, 0 discarded"

    def _check_capabilities(self) -> str:
        return "batched T6, snapshots by API and L1 are not implemented: using the basic path"

    def _git(self, *args: str) -> str:
        return self._run([self._in.git_executable, *args])

    def _run(self, args: list[str]) -> str:
        return self._runner.run(args, self._in.code_root, _TIMEOUT_SECONDS).stdout.strip()


def _major(version: str) -> int:
    match = _MAJOR.match(version)
    if match is None:
        raise ValueError(f"cannot read a version from {version!r}")
    return int(match.group(1))
