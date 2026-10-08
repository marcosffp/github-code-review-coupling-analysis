"""Etapa de snapshots: o commit do branch padrão no fim de cada janela fixa (protocolo 6.6, 7.8)."""

from typing import Final

from revarq.application.roster import RepositoryRoster
from revarq.application.stage_options import StageOptions
from revarq.application.unit_error import as_unit_error
from revarq.application.unit_of_work import RunSummary, UnitOfWorkRunner
from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.ports.progress_store import ProgressStore
from revarq.ports.run_logger import RunLogger
from revarq.ports.snapshot_source import WindowCommitSource
from revarq.ports.storage import RecordReader, RecordWriter

__all__ = ["NO_COMMIT_REASON", "STAGE", "CollectSnapshots", "snapshot_unit"]

STAGE: Final = "collect-snapshots"
NO_COMMIT_REASON: Final = "no commit on the default branch up to the end of the window"
_SEPARATOR: Final = "@"
_LABEL_PREFIX: Final = "W"


def snapshot_unit(repo: RepoId, window: int) -> str:
    """Nome da unidade de trabalho: ``owner__name@W01``."""
    return f"{repo.value}{_SEPARATOR}{_LABEL_PREFIX}{window:02d}"


def _parse_unit(unit: str) -> tuple[RepoId, int]:
    name, _, label = unit.rpartition(_SEPARATOR)
    if not name or not label.startswith(_LABEL_PREFIX) or not label[1:].isdigit():
        raise ContractViolation(f"invalid snapshot unit: {unit!r}")
    return RepoId.parse(name), int(label[1:])


class CollectSnapshots:
    """Grava um snapshot por repositório do roster e por janela da grade fixa.

    A unidade é ``repo@Wkk`` e o grupo de paralelismo é o repositório. Cada unidade pede à fonte
    o último commit do branch padrão com data de commit até o fim da janela e substitui a sua
    única linha em ``snapshots``. Janela sem commit anterior (repositório mais novo que ela) é
    gravada com ``sha`` vazio e o motivo, e não falha. O roster é o de titulares e reservas.
    """

    def __init__(  # noqa: PLR0913 - uma porta ou regra por dependência da etapa
        self,
        *,
        roster_reader: RecordReader[RepositoryRecord],
        source: WindowCommitSource,
        grid: FixedWindowGrid,
        writer: RecordWriter[SnapshotRecord],
        progress: ProgressStore,
        logger: RunLogger,
    ) -> None:
        self._roster_reader = roster_reader
        self._source = source
        self._grid = grid
        self._writer = writer
        self._progress = progress
        self._logger = logger

    def run(self, options: StageOptions) -> RunSummary:
        """Coleta os snapshots dos repositórios aceitos que ``options`` seleciona."""
        roster = RepositoryRoster(self._roster_reader.read_all())
        units = [
            snapshot_unit(record.repo_id, window)
            for record in roster.accepted()
            if options.selects(record.repo_id)
            for window in self._grid.windows()
        ]
        runner = UnitOfWorkRunner(
            STAGE,
            self._progress,
            options.skip_policy(self._progress),
            self._logger,
            max_workers=options.jobs,
        )
        return runner.run(units, self._collect, group_of=_repository_of)

    def _collect(self, unit: str) -> None:
        with as_unit_error(unit):
            repo, window = _parse_unit(unit)
            record = self._snapshot(repo, window)
            self._writer.replace_matching(
                lambda existing: existing.repo_id == repo and existing.window == window, [record]
            )

    def _snapshot(self, repo: RepoId, window: int) -> SnapshotRecord:
        moment = self._grid.snapshot_moment(window)
        commit = self._source.last_commit_until(repo, moment)
        if commit is None:
            return SnapshotRecord(repo, window, moment, None, None, NO_COMMIT_REASON)
        return SnapshotRecord(repo, window, moment, commit.sha, commit.committed_at, None)


def _repository_of(unit: str) -> str:
    return unit.rpartition(_SEPARATOR)[0]
