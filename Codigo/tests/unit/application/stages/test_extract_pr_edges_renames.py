"""``extract-pr-edges`` com renomeações: o GraphQL não traz ``caminho_anterior``, o git traz."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from revarq.domain.errors import PermanentError
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.sha import Sha
from revarq.ports.snapshot_tree import SnapshotTree
from tests.fakes.contract_builders import pull_request_record
from tests.fakes.detail_builders import file_row
from tests.fakes.git_repository import commit_files, git, init_repository, needs_git
from tests.fakes.pr_edge_harness import PrEdgeHarness, real_rename_resolver
from tests.fakes.pr_edge_world import REPO, PrEdgeWorld

pytestmark = needs_git

_PADDING = "".join(f"# line {number} that keeps the file recognisable\n" for number in range(20))
_BASE = {
    "src/pkg/__init__.py": "",
    "src/pkg/core.py": "",
    "src/pkg/api/__init__.py": "",
    "src/pkg/api/views.py": "from pkg.db import models\n" + _PADDING,
    "src/pkg/api/forms.py": "from pkg.db import models\n" + _PADDING.upper(),
    "src/pkg/db/__init__.py": "",
    "src/pkg/db/models.py": "",
}
_VIEWS = "src/pkg/api/views.py"
_ROUTES = "src/pkg/api/routes.py"
_FORMS = "src/pkg/api/forms.py"
_FIELDS = "src/pkg/api/fields.py"


class _Failing:
    def renames(self, repo_dir: Path, parent: str, merge: str) -> Mapping[str, str]:
        raise PermanentError("git cannot answer")


class _Spy:
    """Repassa ao git real e anota as chamadas."""

    def __init__(self, answer: Mapping[str, str] | None = None) -> None:
        self.real = real_rename_resolver()
        self.answer = answer
        self.calls = 0

    def renames(self, repo_dir: Path, parent: str, merge: str) -> Mapping[str, str]:
        self.calls += 1
        if self.answer is not None:
            return self.answer
        return self.real.renames(repo_dir, parent, merge)


def _world(
    base: Path,
    moves: Mapping[str, str],
    edits: Mapping[str, str],
    files: Sequence[tuple[str, FileStatus, str | None]],
) -> PrEdgeWorld:
    """Um PR que renomeia ``moves`` (git mv), edita ``edits`` e traz ``files`` sem o git."""
    repo_dir = init_repository(base / "repo")
    parent = commit_files(repo_dir, _BASE, "base")
    for old, new in moves.items():
        (repo_dir / new).parent.mkdir(parents=True, exist_ok=True)
        git(repo_dir, "mv", old, new)
    merge = commit_files(repo_dir, edits, "pr")
    pr = pull_request_record(
        1,
        "acme/lib",
        parent_sha=Sha(parent),
        merge_commit_sha=Sha(merge),
        fixed_window=1,
        creates_or_removes_module=None,
    )
    rows = tuple(
        file_row(1, path, "acme/lib", status=status, previous_path=previous)
        for path, status, previous in files
    )
    tree = SnapshotTree(24, Sha(merge), repo_dir, tuple(git(repo_dir, "ls-files").splitlines()))
    return PrEdgeWorld(REPO, Language.PYTHON, repo_dir, tree, (parent, merge), (pr,), rows)


def _row(harness: PrEdgeHarness) -> PullRequestEdgeRecord:
    return harness.rows()[1]


def test_a_pure_rename_is_the_old_edge_removed_plus_the_new_one_added(tmp_path: Path) -> None:
    world = _world(tmp_path, {_VIEWS: _ROUTES}, {}, [(_ROUTES, FileStatus.RENAMED, None)])
    harness = PrEdgeHarness(world)

    harness.run()

    row = _row(harness)
    assert row.status is PrEdgeStatus.OK
    assert (row.churn_total, row.churn_between, row.churn_within) == (2, 2, 0)
    assert row.boundary_delta == 0


def test_a_rename_with_a_new_cross_module_import_adds_one_more_edge(tmp_path: Path) -> None:
    changed = "from pkg.db import models\nfrom pkg import core\n" + _PADDING
    world = _world(
        tmp_path, {_VIEWS: _ROUTES}, {_ROUTES: changed}, [(_ROUTES, FileStatus.RENAMED, None)]
    )
    harness = PrEdgeHarness(world)

    harness.run()

    row = _row(harness)
    assert (row.churn_total, row.churn_between, row.boundary_delta) == (3, 3, 1)


def test_several_renames_in_one_pull_request(tmp_path: Path) -> None:
    world = _world(
        tmp_path,
        {_VIEWS: _ROUTES, _FORMS: _FIELDS},
        {},
        [(_FIELDS, FileStatus.RENAMED, None), (_ROUTES, FileStatus.RENAMED, None)],
    )
    harness = PrEdgeHarness(world)

    harness.run()

    row = _row(harness)
    assert (row.churn_total, row.churn_between, row.boundary_delta) == (4, 4, 0)
    assert row.production_files == 2


def test_the_previous_path_is_not_written_back_to_pr_arquivos(tmp_path: Path) -> None:
    world = _world(tmp_path, {_VIEWS: _ROUTES}, {}, [(_ROUTES, FileStatus.RENAMED, None)])
    harness = PrEdgeHarness(world)

    harness.run()

    assert [row.previous_path for row in harness.files.read_all()] == [None]


def test_the_old_module_is_touched_too(tmp_path: Path) -> None:
    world = _world(
        tmp_path,
        {_VIEWS: "src/pkg/db/routes.py"},
        {},
        [("src/pkg/db/routes.py", FileStatus.RENAMED, None)],
    )
    harness = PrEdgeHarness(world)

    harness.run()

    assert _row(harness).touched_modules == ("pkg.api", "pkg.db")


def test_git_is_not_asked_for_files_that_already_have_a_previous_path(tmp_path: Path) -> None:
    world = _world(tmp_path, {_VIEWS: _ROUTES}, {}, [(_ROUTES, FileStatus.RENAMED, _VIEWS)])
    spy = _Spy()
    harness = PrEdgeHarness(world, renames=spy)

    harness.run()

    assert spy.calls == 0
    assert _row(harness).churn_total == 2


def test_git_is_not_asked_when_nothing_was_renamed(tmp_path: Path) -> None:
    world = _world(
        tmp_path,
        {},
        {_VIEWS: "from pkg import core\n" + _PADDING},
        [(_VIEWS, FileStatus.MODIFIED, None)],
    )
    spy = _Spy()
    harness = PrEdgeHarness(world, renames=spy)

    harness.run()

    assert spy.calls == 0
    assert _row(harness).status is PrEdgeStatus.OK


def test_a_copy_counts_only_the_new_file_and_git_is_not_asked(tmp_path: Path) -> None:
    repo_dir = init_repository(tmp_path / "repo")
    parent = commit_files(repo_dir, _BASE, "base")
    merge = commit_files(repo_dir, {_ROUTES: "from pkg.db import models\n" + _PADDING}, "pr")
    pr = pull_request_record(
        1,
        "acme/lib",
        parent_sha=Sha(parent),
        merge_commit_sha=Sha(merge),
        fixed_window=1,
        creates_or_removes_module=None,
    )
    rows = (file_row(1, _ROUTES, "acme/lib", status=FileStatus.COPIED, previous_path=None),)
    tree = SnapshotTree(24, Sha(merge), repo_dir, tuple(git(repo_dir, "ls-files").splitlines()))
    world = PrEdgeWorld(REPO, Language.PYTHON, repo_dir, tree, (parent, merge), (pr,), rows)
    spy = _Spy()
    harness = PrEdgeHarness(world, renames=spy)

    harness.run()

    assert spy.calls == 0
    assert (_row(harness).churn_total, _row(harness).boundary_delta) == (1, 1)


def test_when_git_cannot_answer_the_rename_counts_as_added_and_the_note_says_why(
    tmp_path: Path,
) -> None:
    world = _world(tmp_path, {_VIEWS: _ROUTES}, {}, [(_ROUTES, FileStatus.RENAMED, None)])
    harness = PrEdgeHarness(world, renames=_Failing())

    harness.run()

    row = _row(harness)
    assert row.status is PrEdgeStatus.OK
    assert (row.churn_total, row.boundary_delta) == (1, 1)
    assert len(harness.logger.infos) == 1
    note = harness.logger.infos[0]
    assert "acme__lib#1" in note
    assert "git cannot answer" in note
    assert _ROUTES in note
    assert "added only" in note


def test_a_rename_that_git_does_not_detect_keeps_the_old_behaviour_and_is_noted(
    tmp_path: Path,
) -> None:
    world = _world(tmp_path, {_VIEWS: _ROUTES}, {}, [(_ROUTES, FileStatus.RENAMED, None)])
    harness = PrEdgeHarness(world, renames=_Spy({"other.py": "old.py"}))

    harness.run()

    assert (_row(harness).churn_total, _row(harness).boundary_delta) == (1, 1)
    assert len(harness.logger.infos) == 1
    assert "did not detect" in harness.logger.infos[0]
    assert _ROUTES in harness.logger.infos[0]


def test_a_resolved_rename_writes_no_note(tmp_path: Path) -> None:
    world = _world(tmp_path, {_VIEWS: _ROUTES}, {}, [(_ROUTES, FileStatus.RENAMED, None)])
    harness = PrEdgeHarness(world)

    harness.run()

    assert harness.logger.infos == []
