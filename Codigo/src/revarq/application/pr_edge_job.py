"""Um PR a processar na etapa ``extract-pr-edges``: o registro e os seus arquivos de produção."""

from collections.abc import Iterable
from dataclasses import dataclass

from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.frozen_layout import FrozenLayout
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["PullRequestEdgeJob", "edge_unit"]

_SEPARATOR = "#"
_CREATED = frozenset({FileStatus.ADDED, FileStatus.COPIED})


def edge_unit(repo: RepoId, pr_id: int) -> str:
    """Nome da unidade de trabalho: ``owner__name#123``."""
    return f"{repo.value}{_SEPARATOR}{pr_id}"


@dataclass(frozen=True, slots=True)
class PullRequestEdgeJob:
    """O PR e os arquivos de produção que ele alterou (``pr_arquivos`` com ``e_producao``).

    Os caminhos pedidos à extração são os do commit pai (o caminho antigo de um arquivo
    renomeado; nenhum para um arquivo adicionado ou copiado, pois a origem da cópia não mudou) e
    os do commit de merge (o caminho novo; nenhum para um arquivo removido). Uma renomeação vira,
    assim, a aresta antiga removida mais a aresta nova adicionada.
    """

    pr: PullRequestRecord
    files: tuple[PullRequestFileRecord, ...]

    @property
    def unit(self) -> str:
        return edge_unit(self.pr.repo_id, self.pr.pr_id)

    @property
    def parent_commit(self) -> str:
        return self.pr.parent_sha.value

    @property
    def merge_commit(self) -> str:
        return self.pr.merge_commit_sha.value

    def parent_paths(self) -> tuple[str, ...]:
        return _sorted(_parent_path(file) for file in self.files)

    def merge_paths(self) -> tuple[str, ...]:
        return _sorted(_merge_path(file) for file in self.files)

    def touched_modules(self, layout: FrozenLayout) -> tuple[str, ...]:
        """Módulos congelados dos arquivos alterados (o caminho novo e, se renomeado, o antigo)."""
        paths = [file.path for file in self.files]
        paths += [
            file.previous_path
            for file in self.files
            if file.status is FileStatus.RENAMED and file.previous_path is not None
        ]
        modules = (layout.module_of(path) for path in paths)
        return tuple(sorted({module for module in modules if module is not None}))


def _parent_path(file: PullRequestFileRecord) -> str | None:
    if file.status in _CREATED:
        return None
    return file.previous_path if file.previous_path is not None else file.path


def _merge_path(file: PullRequestFileRecord) -> str | None:
    return None if file.status is FileStatus.REMOVED else file.path


def _sorted(paths: Iterable[str | None]) -> tuple[str, ...]:
    return tuple(sorted({path for path in paths if path is not None}))
