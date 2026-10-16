"""Teste de fumaça do Preflight: 1 repositório pequeno e seus PRs reais, em pasta temporária."""

import sqlite3
import tempfile
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from revarq.application.funnel_v13.evidence import COLLECT_AFTER, COLLECT_UNTIL
from revarq.config.app_config import AppConfig
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.repo_id import RepoId
from revarq.factories.container import Container, ContainerOverrides
from revarq.ports.preflight import SmokeResult

__all__ = ["ContainerSmokeTest"]


class ContainerSmokeTest:
    """Busca o repositório e seus PRs mesclados pelas mesmas fontes da coleta e os grava em um
    SQLite temporário. A pasta de dados, o cache e o log do teste vivem em um diretório que some
    ao fim; nada disso entra no conjunto de dados. Descarte = linhas ``FAILURE`` do log.
    """

    def __init__(
        self,
        config: AppConfig,
        environ: Mapping[str, str],
        overrides: ContainerOverrides | None = None,
    ) -> None:
        self._config = config
        self._environ = environ
        self._overrides = overrides

    def run(self) -> SmokeResult:
        name = self._config.preflight.smoke_repo
        if name is None:
            raise ConfigurationError("preflight.smoke_repo is not configured")
        repo = RepoId.parse(name)
        with tempfile.TemporaryDirectory(prefix="revarq-smoke-") as directory:
            root = Path(directory)
            config = replace(self._config, run=replace(self._config.run, data_dir=root))
            with Container(config, self._environ, self._overrides) as container:
                info, pull_requests = container.smoke_sources()
                branch = info.metadata(repo).default_branch
                found = pull_requests.merged_between(repo, branch, COLLECT_AFTER, COLLECT_UNTIL)
                persisted = _persist(root / "smoke.sqlite", [(pr.number, pr.title) for pr in found])
                discarded = _failures(container.paths.log_file(config.run.member))
        return SmokeResult(persisted, discarded)


def _persist(database: Path, rows: list[tuple[int, str]]) -> int:
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE pr (number INTEGER PRIMARY KEY, title TEXT)")
        with connection:
            connection.executemany("INSERT INTO pr VALUES (?, ?)", rows)
        return int(connection.execute("SELECT COUNT(*) FROM pr").fetchone()[0])
    finally:
        connection.close()


def _failures(log: Path) -> int:
    if not log.exists():
        return 0
    return sum(" FAILURE " in line for line in log.read_text(encoding="utf-8").splitlines())
