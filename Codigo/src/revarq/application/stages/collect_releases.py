"""Etapa 2: coleta das releases estáveis de cada repositório aceito."""

from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import PermanentError
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.ports.progress_store import ProgressStore
from revarq.ports.release_source import ReleaseSource
from revarq.ports.run_logger import RunLogger
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["STAGE", "CollectReleases"]

STAGE = "collect-releases"


class CollectReleases:
    """Grava R0 a R(N-1) de cada titular e reserva, uma unidade por repositório."""

    def __init__(  # noqa: PLR0913 - uma porta ou regra por dependência da etapa
        self,
        *,
        roster_reader: RecordReader[RepositoryRecord],
        release_source: ReleaseSource,
        selector: ReleaseSelector,
        release_count: int,
        writer: RecordWriter[ReleaseRecord],
        progress: ProgressStore,
        logger: RunLogger,
    ) -> None:
        self._roster_reader = roster_reader
        self._release_source = release_source
        self._selector = selector
        self._release_count = release_count
        self._writer = writer
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        """Coleta as releases dos repositórios aceitos que ``options`` seleciona."""
        roster = RepositoryRoster(self._roster_reader.read_all())
        units = [
            record.repo_id.value for record in roster.accepted() if options.selects(record.repo_id)
        ]
        runner = UnitOfWorkRunner(
            STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        # a unidade é o repositório, então cada repositório é o seu próprio grupo
        return runner.run(units, self._collect)

    def _collect(self, unit: str) -> None:
        """Seleciona e grava as releases do repositório, substituindo as anteriores."""
        with as_unit_error(unit):
            repo = RepoId.parse(unit)
            releases = self._selector.select(repo, self._release_source.tags(repo))
            if len(releases) < self._release_count:
                raise PermanentError(
                    f"{unit}: found {len(releases)} stable releases, need {self._release_count}"
                )
            self._writer.replace_matching(lambda record: record.repo_id == repo, releases)
