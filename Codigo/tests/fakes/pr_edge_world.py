"""Repositório git real com PRs sintéticos para os testes da etapa ``extract-pr-edges``.

Pacote Python ``pkg`` em ``src/pkg`` (módulos ``core``, ``pkg.api``, ``pkg.db``, ``pkg.ui`` e
``pkg.cache``, este só no fim da história). Cada PR é um commit: o pai é o commit anterior e o
merge é o próprio commit. ``EXPECTED`` traz as respostas esperadas, calculadas à mão.
"""

from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import Final

from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.rules.file_classification import ExclusionReason
from revarq.ports.snapshot_tree import SnapshotTree
from tests.fakes.contract_builders import pull_request_record, release_date
from tests.fakes.detail_builders import file_row
from tests.fakes.git_repository import commit_files, git, init_repository

__all__ = ["EXPECTED", "MISSING_PARENT", "Expected", "PrEdgeWorld", "build_pr_edge_world"]

REPO = RepoId("acme", "lib")
MISSING_PARENT: Final = Sha("f" * 40)
_SRC = "src/pkg"


@dataclass(frozen=True, slots=True)
class Expected:
    status: PrEdgeStatus
    total: int | None = None
    between: int | None = None
    within: int | None = None
    delta: int | None = None
    modules: tuple[str, ...] = ()
    creates_module: bool | None = False
    files: int = 1


EXPECTED: Final[dict[int, Expected]] = {
    # aresta entre módulos adicionada: no piloto contava ce(api) + ca(db) = 2; aqui conta 1
    1: Expected(PrEdgeStatus.OK, 1, 1, 0, 1, ("pkg.api",)),
    2: Expected(PrEdgeStatus.OK, 1, 1, 0, -1, ("pkg.api",)),  # aresta removida
    3: Expected(PrEdgeStatus.OK, 1, 0, 1, 0, ("pkg.db",)),  # aresta intra
    4: Expected(PrEdgeStatus.OK, 0, 0, 0, 0, ("core",)),  # mudança sem import
    5: Expected(PrEdgeStatus.OK, 2, 2, 0, 0, ("pkg.ui",)),  # renomeação: antiga sai, nova entra
    6: Expected(PrEdgeStatus.OK, 2, 1, 1, 1, ("pkg.api",)),  # arquivo criado que importa
    7: Expected(PrEdgeStatus.OK, 2, 1, 1, -1, ("pkg.api",)),  # arquivo removido
    8: Expected(PrEdgeStatus.OK, 1, 1, 0, 1, ("pkg.cache",), True, 2),  # cria um módulo
    9: Expected(PrEdgeStatus.NO_PRODUCTION_FILES, 0, 0, 0, 0, (), False, 0),  # só teste
    10: Expected(PrEdgeStatus.FAILURE, modules=("pkg.api",), creates_module=None),
}

_BASE = {
    f"{_SRC}/__init__.py": "",
    f"{_SRC}/core.py": "",
    f"{_SRC}/api/__init__.py": "",
    f"{_SRC}/api/views.py": "",
    f"{_SRC}/db/__init__.py": "",
    f"{_SRC}/db/models.py": "",
    f"{_SRC}/db/helpers.py": "",
    f"{_SRC}/ui/__init__.py": "",
    f"{_SRC}/ui/widgets.py": "from pkg.db import models\n",
    "tests/test_core.py": "",
}
_CHANGES: Final[tuple[dict[str, str | None], ...]] = (
    {f"{_SRC}/api/views.py": "from pkg.db import models\n"},
    {f"{_SRC}/api/views.py": ""},
    {f"{_SRC}/db/models.py": "from pkg.db import helpers\n"},
    {f"{_SRC}/core.py": "X = 1\n"},
    {f"{_SRC}/ui/widgets.py": None, f"{_SRC}/ui/controls.py": "from pkg.db import models\n"},
    {f"{_SRC}/api/extra.py": "from pkg import core\nfrom pkg.api import views\n"},
    {f"{_SRC}/api/extra.py": None},
    {f"{_SRC}/cache/__init__.py": "", f"{_SRC}/cache/store.py": "from pkg import core\n"},
    {"tests/test_core.py": "def test():\n    pass\n"},
)


@dataclass(frozen=True, slots=True)
class PrEdgeWorld:
    repo: RepoId
    language: Language
    repo_dir: Path
    tree: SnapshotTree
    commits: tuple[str, ...]
    pull_requests: tuple[PullRequestRecord, ...]
    files: tuple[PullRequestFileRecord, ...]


def build_pr_edge_world(directory: Path, name: str = "lib") -> PrEdgeWorld:
    """Cria o repositório em ``directory/repo``, com os 9 PRs e o PR 10 de pai ausente."""
    full_name = f"acme/{name}"
    repo_dir = init_repository(directory / "repo")
    commits = [commit_files(repo_dir, _BASE, "base")]
    commits += [commit_files(repo_dir, change, f"pr {number}") for number, change in _numbered()]
    tracked = tuple(git(repo_dir, "ls-files").splitlines())
    tree = SnapshotTree(24, Sha(commits[-1]), repo_dir, tracked)
    pull_requests = tuple(
        _pull_request(number, commits, full_name) for number in range(1, len(commits))
    )
    broken = _pull_request(10, commits, full_name, parent=MISSING_PARENT, merge_index=4)
    return PrEdgeWorld(
        RepoId.from_full_name(full_name),
        Language.PYTHON,
        repo_dir,
        tree,
        tuple(commits),
        (*pull_requests, broken),
        _file_rows(full_name),
    )


def _numbered() -> list[tuple[int, dict[str, str | None]]]:
    return list(enumerate(_CHANGES, start=1))


def _pull_request(
    number: int,
    commits: list[str],
    full_name: str,
    *,
    parent: Sha | None = None,
    merge_index: int | None = None,
) -> PullRequestRecord:
    merge = commits[number if merge_index is None else merge_index]
    return pull_request_record(
        number,
        full_name,
        parent_sha=parent if parent is not None else Sha(commits[number - 1]),
        merge_commit_sha=Sha(merge),
        merged_at=release_date(0) + timedelta(days=2, hours=number),
        created_at=release_date(0) + timedelta(days=1),
        fixed_window=1,
        creates_or_removes_module=None,
    )


def _row(
    number: int, path: str, status: FileStatus, *, previous: str | None = None
) -> PullRequestFileRecord:
    return file_row(number, path, "acme/lib", status=status, previous_path=previous, module="x")


def _test_row(number: int, path: str) -> PullRequestFileRecord:
    return file_row(
        number,
        path,
        "acme/lib",
        is_production=False,
        module=None,
        exclusion_reason=ExclusionReason.TEST,
    )


def _file_rows(full_name: str) -> tuple[PullRequestFileRecord, ...]:
    repo = RepoId.from_full_name(full_name)
    rows = _template_rows()
    return tuple(replace(row, repo_id=repo) for row in rows)


def _template_rows() -> tuple[PullRequestFileRecord, ...]:
    modified, added, removed = FileStatus.MODIFIED, FileStatus.ADDED, FileStatus.REMOVED
    return (
        _row(1, f"{_SRC}/api/views.py", modified),
        _row(2, f"{_SRC}/api/views.py", modified),
        _row(3, f"{_SRC}/db/models.py", modified),
        _row(4, f"{_SRC}/core.py", modified),
        _row(
            5,
            f"{_SRC}/ui/controls.py",
            FileStatus.RENAMED,
            previous=f"{_SRC}/ui/widgets.py",
        ),
        _row(6, f"{_SRC}/api/extra.py", added),
        _row(7, f"{_SRC}/api/extra.py", removed),
        _row(8, f"{_SRC}/cache/__init__.py", added),
        _row(8, f"{_SRC}/cache/store.py", added),
        _test_row(9, "tests/test_core.py"),
        _row(10, f"{_SRC}/api/views.py", modified),
    )
