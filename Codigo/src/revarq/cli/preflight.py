"""Comando ``preflight``: a verificação única antes da coleta (documento v1.3, seção 9.1)."""

import argparse
import hashlib
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import httpx

from revarq.adapters.preflight.account_registry import load_account_registry
from revarq.adapters.preflight.github_account_probe import GitHubAccountProbe
from revarq.adapters.preflight.pid_lock import PidFileLock
from revarq.adapters.preflight.sqlite_persistence_check import SqlitePersistenceCheck
from revarq.adapters.preflight.system_resources import LocalSystemResources
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.application.preflight.preflight import Preflight, PreflightInputs, bots_hash
from revarq.config.app_config import AppConfig
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError, RevarqError
from revarq.domain.preflight.report import EXIT_ABORT
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.factories.github_http_stack import read_tokens
from revarq.factories.preflight_smoke import ContainerSmokeTest

__all__ = ["main"]

DEFAULT_CONFIG = "revarq.toml"
_CODE_ROOT = Path(__file__).resolve().parents[3]


def main(argv: Sequence[str] | None = None, environ: Mapping[str, str] = os.environ) -> int:
    parser = argparse.ArgumentParser(description="verify the machine and the setup before the run")
    parser.add_argument("--config", type=Path, default=Path(DEFAULT_CONFIG), help="arquivo TOML")
    args = parser.parse_args(argv)
    try:
        report = _preflight(load_config(args.config), args.config, environ).run()
    except RevarqError as error:
        print(f"preflight aborted: {error}", file=sys.stderr)
        return EXIT_ABORT
    print(report.render())
    return report.exit_code


def _preflight(config: AppConfig, config_path: Path, environ: Mapping[str, str]) -> Preflight:
    tokens = read_tokens(environ, config.github.tokens_env)
    logins = [*AiAgentDetector(config.bots.ai_agent_logins).logins, *config.bots.extra_logins]
    inputs = PreflightInputs(
        config=config.preflight,
        member=config.run.member,
        config_hash=_file_hash(config_path),
        bots_digest=bots_hash(logins),
        bots_count=len({login.lower() for login in logins}),
        data_dir=config.run.data_dir,
        code_root=_CODE_ROOT,
        git_executable=config.extractors.git_executable,
        node_executable="node",
        uv_executable="uv",
        registry=load_account_registry(config.preflight.accounts_registry),
    )
    http = httpx.Client(timeout=config.github.timeout_seconds)
    return Preflight(
        inputs,
        SubprocessRunner(),
        GitHubAccountProbe(http, tokens, config.github.api_url, config.github.graphql_url),
        LocalSystemResources(),
        SqlitePersistenceCheck(),
        PidFileLock(config.run.data_dir),
        ContainerSmokeTest(config, environ),
    )


def _file_hash(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as error:
        raise ConfigurationError(f"cannot read {path}: {error}") from error
