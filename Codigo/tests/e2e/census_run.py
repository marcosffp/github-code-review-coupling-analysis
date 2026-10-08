"""Uma execução do pipeline sobre o mundo do censo, numa pasta própria, só com fakes."""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.qc.csv_collection_qc_store import CsvCollectionQcStore
from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.cli.aggregate_coupling import main as aggregate_coupling
from revarq.cli.check_repo import main as check_repo
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.collect_releases import main as collect_releases
from revarq.cli.compute_delta import main as compute_delta
from revarq.cli.export_csv import main as export_csv
from revarq.cli.extract_edges import main as extract_edges
from revarq.cli.validate import main as validate
from revarq.config.app_config import AppConfig
from revarq.domain.models.collection_qc_record import CollectionQcRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.factories.container import Container
from revarq.factories.storage_factory import StorageFactory
from tests.e2e.world import CensusWorld, build_census_world
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.census_scenario import CensusRepo

type Command = Callable[[Sequence[str] | None], int]

__all__ = ["MEMBERS", "PIPELINE", "CensusRun", "Command", "rows_by_id"]

MEMBERS = {Language.PYTHON: Member.P5, Language.TYPESCRIPT: Member.P6}
PIPELINE: tuple[Command, ...] = (
    collect_releases,
    check_repo,
    collect_prs,
    extract_edges,
    aggregate_coupling,
    compute_delta,
    validate,
)
_DETERMINISTIC_LOGS = ("qc_coleta_{}.csv", "metadados_{}.json")


class CensusRun:
    """Config, mundo falso e armazenamento de uma execução; cada comando liga o ``Container``."""

    def __init__(
        self,
        directory: Path,
        adapter: str,
        *,
        language: Language = Language.PYTHON,
        world: CensusWorld | None = None,
    ) -> None:
        directory.mkdir(parents=True)
        self.adapter = adapter
        self.language = language
        self.member = MEMBERS[language]
        self.config: AppConfig = build_app_config(directory, self.member, adapter)
        self.config_file = directory / "revarq.toml"
        self.world = world if world is not None else build_census_world()
        self.data_dir = self.config.run.data_dir
        self.backend: StorageBackend = StorageFactory().create(adapter, self.data_dir)
        self.write_roster()

    @property
    def repos(self) -> tuple[CensusRepo, ...]:
        """Os repositórios do integrante: um integrante tem uma única linguagem."""
        return tuple(repo for repo in self.world.repos if repo.language is self.language)

    def write_roster(self) -> None:
        """Titulares à mão: o sorteio exige 20 por linguagem e o mundo é pequeno."""
        starters = [
            RepositoryRecord(
                repo_id=repo.repo_id,
                member=self.member,
                language=repo.language,
                status=RepositoryStatus.STARTER,
                draw_position=position,
            )
            for position, repo in enumerate(self.repos, start=1)
        ]
        self.backend.writer(REPOS_SCHEMA, self.member.value).overwrite(starters)

    def command(self, command: Command, *options: str) -> int:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(
                "revarq.cli.common.Container",
                lambda loaded: Container(loaded, {}, self.world.overrides),
            )
            return command(["--config", str(self.config_file), *options])

    def run(self, commands: Sequence[Command], *options: str) -> list[int]:
        return [self.command(stage, *options) for stage in commands]

    def pipeline(self, *options: str) -> list[int]:
        """As etapas 2 a 8 (até a validação)."""
        return self.run(PIPELINE, *options)

    def export(self) -> dict[str, bytes]:
        """Roda ``revarq-export-csv`` e devolve os bytes de cada arquivo exportado."""
        assert self.command(export_csv) == 0
        return self.exported()

    def exported(self) -> dict[str, bytes]:
        folder = self.data_dir / "exportacao"
        return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}

    def deterministic_logs(self) -> dict[str, bytes]:
        """O controle de qualidade e os metadados, que não dependem de tempo nem de threads."""
        logs = self.data_dir / "logs"
        return {
            name.format(self.member.value): (logs / name.format(self.member.value)).read_bytes()
            for name in _DETERMINISTIC_LOGS
        }

    def records(self, schema: Schema[Any]) -> list[Any]:
        return self.backend.reader(schema, self.member.value).read_all()

    def pull_requests(self, repo: RepoId) -> list[PullRequestRecord]:
        return [pr for pr in self.records(PULL_REQUESTS_SCHEMA) if pr.repo_id == repo]

    def stored_numbers(self, repo: RepoId) -> frozenset[int]:
        return frozenset(pr.pr_id for pr in self.pull_requests(repo))

    def rows_of_pull_requests(self) -> list[tuple[str, ...]]:
        return [
            tuple(PULL_REQUESTS_SCHEMA.encode(pr).values())
            for pr in self.records(PULL_REQUESTS_SCHEMA)
        ]

    def qc_rows(self) -> list[CollectionQcRecord]:
        return CsvCollectionQcStore(
            self.data_dir / "logs" / f"qc_coleta_{self.member.value}.csv"
        ).read_all()

    def read_exported(self, schema: Schema[Any]) -> list[Any]:
        path = self.data_dir / "exportacao" / f"{schema.name}_{self.member.value}.csv"
        return CsvRecordReader(path, schema).read_all()

    def validation_report(self) -> str:
        return (self.data_dir / "logs" / f"validacao_{self.member.value}.txt").read_text(
            encoding="utf-8"
        )


def rows_by_id(rows: Sequence[Any], key: str) -> dict[str, Any]:
    """Linhas de detalhe pelo id (``review_id`` ou ``comment_id``)."""
    return {getattr(row, key): row for row in rows}
