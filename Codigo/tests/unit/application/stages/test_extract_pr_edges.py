from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from revarq.adapters.extractors.ts_import_lister import ImportLister
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.import_edges import OutEdges
from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.snapshot_tree import SnapshotTree
from tests.fakes.contract_builders import pull_request_record
from tests.fakes.detail_builders import file_row
from tests.fakes.git_repository import commit_files, git, init_repository, needs_git
from tests.fakes.node_typescript import SKIP_REASON, node_lister
from tests.fakes.pr_edge_harness import PrEdgeHarness, real_extractor
from tests.fakes.pr_edge_world import (
    EXPECTED,
    MISSING_PARENT,
    REPO,
    PrEdgeWorld,
    build_pr_edge_world,
)
from tests.fakes.regex_import_lister import RegexImportLister

pytestmark = needs_git

_FAILING = 10


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> PrEdgeWorld:
    return build_pr_edge_world(tmp_path_factory.mktemp("pr_edges"))


class _SpyExtractor:
    """Repassa ao extrator real e anota o que foi pedido."""

    def __init__(self) -> None:
        self.real, _ = real_extractor(RegexImportLister())
        self.calls: list[Mapping[str, Sequence[str]]] = []

    def extract(self, repo_dir: Path, commit: str, paths: Sequence[str]) -> Mapping[str, OutEdges]:
        return self.real.extract(repo_dir, commit, paths)

    def extract_many(
        self, repo_dir: Path, requests: Mapping[str, Sequence[str]]
    ) -> Mapping[str, Mapping[str, OutEdges]]:
        self.calls.append(dict(requests))
        return self.real.extract_many(repo_dir, requests)

    def commits(self) -> set[str]:
        return {commit for call in self.calls for commit in call}


def _good(world: PrEdgeWorld) -> PrEdgeWorld:
    """O mundo sem o PR 10 (pai ausente), para os testes que contam chamadas."""
    kept = tuple(pr for pr in world.pull_requests if pr.pr_id != _FAILING)
    files = tuple(row for row in world.files if row.pr_id != _FAILING)
    return replace(world, pull_requests=kept, files=files)


# --- respostas por PR --------------------------------------------------------------------


@pytest.mark.parametrize("number", sorted(set(EXPECTED) - {_FAILING}))
def test_each_synthetic_pull_request_has_the_expected_layered_responses(
    world: PrEdgeWorld, number: int
) -> None:
    harness = PrEdgeHarness(world)

    harness.run()

    row = harness.rows()[number]
    expected = EXPECTED[number]
    assert row.status is expected.status
    assert row.reason is None
    assert (row.churn_total, row.churn_between, row.churn_within, row.boundary_delta) == (
        expected.total,
        expected.between,
        expected.within,
        expected.delta,
    )
    assert row.touched_modules == expected.modules
    assert row.creates_or_removes_module is expected.creates_module
    assert row.production_files == expected.files


def test_an_edge_between_two_modules_is_counted_once_in_the_pair(world: PrEdgeWorld) -> None:
    """L19: no piloto esta aresta somava ce(api) e ca(db) e dava 2."""
    harness = PrEdgeHarness(world)

    harness.run()

    row = harness.rows()[1]
    assert (row.churn_total, row.churn_between, row.boundary_delta) == (1, 1, 1)


def test_the_per_file_responses_divide_by_the_changed_production_files(
    world: PrEdgeWorld,
) -> None:
    harness = PrEdgeHarness(world)

    harness.run()

    two_files = harness.rows()[8]  # 1 aresta entre, 2 arquivos de produção alterados
    assert two_files.production_files == 2
    assert two_files.per_file == (0.5, 0.5, 0.0, 0.5)
    one_file = harness.rows()[6]
    assert one_file.per_file == (2.0, 1.0, 1.0, 1.0)
    assert harness.rows()[2].boundary_delta_per_file == -1.0


def test_a_pull_request_without_production_files_has_zero_responses(world: PrEdgeWorld) -> None:
    harness = PrEdgeHarness(world)

    harness.run()

    row = harness.rows()[9]
    assert row.status is PrEdgeStatus.NO_PRODUCTION_FILES
    assert row.counts == (0, 0, 0, 0)
    assert row.per_file == (None, None, None, None)
    assert (row.production_files, row.unresolved) == (0, 0)


def test_a_pull_request_without_production_files_never_touches_git(world: PrEdgeWorld) -> None:
    spy = _SpyExtractor()
    harness = PrEdgeHarness(_good(world), extractor=spy)

    harness.run()

    assert world.commits[9] not in spy.commits()  # o merge do PR 9 só existe para ele


def test_the_large_flag_is_copied_from_the_census(world: PrEdgeWorld) -> None:
    large = tuple(replace(pr, large=pr.pr_id == 4) for pr in _good(world).pull_requests)
    harness = PrEdgeHarness(replace(_good(world), pull_requests=large))

    harness.run()

    assert {number: row.large for number, row in harness.rows().items()} == {
        number: number == 4 for number in range(1, 10)
    }


def test_pull_requests_outside_the_fixed_grid_are_not_processed(world: PrEdgeWorld) -> None:
    prs = tuple(
        replace(pr, fixed_window=None) if pr.pr_id <= 5 else pr for pr in world.pull_requests
    )
    harness = PrEdgeHarness(replace(world, pull_requests=prs))

    harness.run()

    assert sorted(harness.rows()) == [6, 7, 8, 9, 10]


def test_repositories_not_selected_are_not_processed(world: PrEdgeWorld) -> None:
    harness = PrEdgeHarness(world)

    summary = harness.run(only=frozenset({RepoId("other", "repo")}))

    assert summary.completed == ()
    assert harness.rows() == {}


# --- falha isolada -----------------------------------------------------------------------


def test_a_missing_parent_commit_fails_only_that_pull_request(world: PrEdgeWorld) -> None:
    harness = PrEdgeHarness(world)

    summary = harness.run()

    failed = harness.rows()[_FAILING]
    assert failed.status is PrEdgeStatus.FAILURE
    assert failed.reason is not None
    assert f"parent commit {MISSING_PARENT.value}" in failed.reason
    assert failed.counts == (None, None, None, None)
    assert failed.creates_or_removes_module is None
    assert summary.failed == (f"{REPO.value}#{_FAILING}",)
    assert len(summary.completed) == 9
    assert harness.rows()[1].status is PrEdgeStatus.OK
    assert harness.status_of(_FAILING, REPO) is ProgressStatus.FAILURE
    assert harness.status_of(1, REPO) is ProgressStatus.OK
    assert harness.logger.failures[0][0] == f"{REPO.value}#{_FAILING}"


def test_a_failing_batch_is_retried_one_pull_request_at_a_time(world: PrEdgeWorld) -> None:
    spy = _SpyExtractor()
    harness = PrEdgeHarness(world, extractor=spy)

    harness.run()

    assert (
        len(spy.calls) == 1 + 9
    )  # o lote inteiro e depois cada um dos 9 PRs com arquivos de produção
    assert harness.rows()[3].status is PrEdgeStatus.OK


def test_a_repository_without_snapshot_fails_each_pull_request_not_the_run(
    world: PrEdgeWorld,
) -> None:
    harness = PrEdgeHarness(world, trees={})

    summary = harness.run()

    assert summary.completed == ()
    assert len(summary.failed) == 10
    assert harness.rows() == {}
    assert all(reason for _, reason in harness.logger.failures)
    assert harness.status_of(1, REPO) is ProgressStatus.FAILURE


def test_a_changed_file_that_cannot_be_read_fails_the_pull_request(tmp_path: Path) -> None:
    world = _small_world(
        tmp_path,
        {"src/pkg/__init__.py": "", "src/pkg/a.py": "import pkg\n"},
        {"src/pkg/a.py": "def broken(:\n"},
        [("src/pkg/a.py", FileStatus.MODIFIED, None)],
    )
    harness = PrEdgeHarness(world)

    harness.run()

    row = harness.rows()[1]
    assert row.status is PrEdgeStatus.FAILURE
    assert row.reason is not None
    assert "merge commit: src/pkg/a.py" in row.reason


# --- lotes, gravação e retomada -----------------------------------------------------------


def test_one_extraction_request_per_batch(world: PrEdgeWorld) -> None:
    spy = _SpyExtractor()
    harness = PrEdgeHarness(_good(world), extractor=spy, batch_size=4)

    harness.run()

    # 9 PRs em 3 lotes de 4, 4 e 1; o lote do PR 9 (sem arquivo de produção) não pede nada
    assert len(spy.calls) == 2
    assert sorted(harness.rows()) == list(range(1, 10))


def test_each_batch_is_written_with_a_single_replace(world: PrEdgeWorld) -> None:
    harness = PrEdgeHarness(_good(world), batch_size=4)
    calls: list[int] = []
    original = harness.edges.replace_matching

    def counting(predicate: Callable[..., bool], records: Iterable[PullRequestEdgeRecord]) -> None:
        batch = list(records)
        calls.append(len(batch))
        original(predicate, batch)

    harness.edges.replace_matching = counting  # type: ignore[method-assign]

    harness.run()

    assert calls == [4, 4, 1]  # 9 PRs em lotes de 4, cada lote numa só gravação


def test_resuming_skips_the_pull_requests_already_ok(world: PrEdgeWorld) -> None:
    spy = _SpyExtractor()
    harness = PrEdgeHarness(world, extractor=spy)
    harness.run()
    spy.calls.clear()

    summary = harness.run()

    assert len(summary.skipped) == 9
    assert summary.failed == (f"{REPO.value}#{_FAILING}",)  # a falha é refeita
    assert spy.commits() <= {MISSING_PARENT.value, world.commits[4]}


def test_force_redoes_every_pull_request(world: PrEdgeWorld) -> None:
    harness = PrEdgeHarness(_good(world))
    harness.run()

    summary = harness.run(force=True)

    assert len(summary.completed) == 9
    assert summary.skipped == ()


def test_a_second_run_changes_nothing(world: PrEdgeWorld) -> None:
    harness = PrEdgeHarness(world, timer=lambda: 0.0)
    harness.run()
    first = (harness.rows(), harness.pr_marks())

    harness.run(force=True)

    assert (harness.rows(), harness.pr_marks()) == first


# --- cria_ou_remove_modulo em pr_dados -----------------------------------------------------


def test_the_module_mark_of_pr_dados_is_filled_by_the_stage(world: PrEdgeWorld) -> None:
    harness = PrEdgeHarness(world)
    assert set(harness.pr_marks().values()) == {None}

    harness.run()

    marks = harness.pr_marks()
    assert marks[8] is True
    assert [number for number, mark in marks.items() if mark is False] == [1, 2, 3, 4, 5, 6, 7, 9]
    assert marks[_FAILING] is None  # falha: a marca segue desconhecida


def test_only_the_pr_dados_rows_whose_mark_changes_are_rewritten(world: PrEdgeWorld) -> None:
    already = tuple(
        replace(pr, creates_or_removes_module=False) if pr.pr_id <= 8 else pr
        for pr in _good(world).pull_requests
    )
    harness = PrEdgeHarness(replace(_good(world), pull_requests=already))
    written: list[set[int]] = []
    original = harness.pull_requests.replace_matching

    def spy(predicate: Callable[..., bool], records: Iterable[object]) -> None:
        written.append({getattr(record, "pr_id") for record in records})  # noqa: B009
        original(predicate, records)  # type: ignore[arg-type]

    harness.pull_requests.replace_matching = spy  # type: ignore[method-assign]

    harness.run()

    assert written == [{8, 9}]  # PR 8 (False -> True) e PR 9 (None -> False); os outros já tinham


def test_the_rest_of_pr_dados_is_untouched(world: PrEdgeWorld) -> None:
    harness = PrEdgeHarness(_good(world))
    before = {
        pr.pr_id: replace(pr, creates_or_removes_module=None)
        for pr in harness.pull_requests.read_all()
    }

    harness.run()

    after = {
        pr.pr_id: replace(pr, creates_or_removes_module=None)
        for pr in harness.pull_requests.read_all()
    }
    assert after == before


# --- renomeação e tempo --------------------------------------------------------------------


def test_a_rename_counts_the_old_edge_as_removed_and_the_new_one_as_added(
    world: PrEdgeWorld,
) -> None:
    harness = PrEdgeHarness(world)

    harness.run()

    row = harness.rows()[5]
    assert (row.churn_total, row.boundary_delta) == (2, 0)  # sem import novo, o churn é 2


def test_the_time_is_measured_with_the_injected_timer(world: PrEdgeWorld) -> None:
    ticks = iter(range(0, 10_000))
    harness = PrEdgeHarness(_good(world), timer=lambda: next(ticks) * 0.001)

    harness.run()

    assert all(row.elapsed_ms >= 0 for row in harness.rows().values())
    assert harness.rows()[9].elapsed_ms == 0


# --- TypeScript ------------------------------------------------------------------------


def _small_world(
    base: Path,
    first: Mapping[str, str],
    change: Mapping[str, str | None],
    files: Sequence[tuple[str, FileStatus, str | None]],
    language: Language = Language.PYTHON,
) -> PrEdgeWorld:
    repo_dir = init_repository(base / "repo")
    parent = commit_files(repo_dir, first, "base")
    merge = commit_files(repo_dir, change, "pr")
    tracked = tuple(git(repo_dir, "ls-files").splitlines())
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
    tree = SnapshotTree(24, Sha(merge), repo_dir, tracked)
    return PrEdgeWorld(REPO, language, repo_dir, tree, (parent, merge), (pr,), rows)


_TS_BASE = {
    "package.json": '{"workspaces": ["packages/*"]}',
    "packages/core/package.json": '{"name": "@acme/core"}',
    "packages/core/src/index.ts": "export const x = 1;\n",
    "packages/ui/package.json": '{"name": "@acme/ui"}',
    "packages/ui/src/button.ts": "export const b = 1;\n",
}
_TS_CHANGE: dict[str, str | None] = {
    "packages/ui/src/button.ts": 'import { x } from "../../core/src/index";\nexport const b = x;\n'
}


@pytest.fixture(params=["regex", "node"])
def ts_lister(request: pytest.FixtureRequest, tmp_path: Path) -> ImportLister:
    if request.param == "regex":
        return RegexImportLister()
    real = node_lister(tmp_path)
    if real is None:
        pytest.skip(SKIP_REASON)
    return real


def test_typescript_edges_between_workspace_packages(
    tmp_path: Path, ts_lister: ImportLister
) -> None:
    world = _small_world(
        tmp_path,
        _TS_BASE,
        _TS_CHANGE,
        [("packages/ui/src/button.ts", FileStatus.MODIFIED, None)],
        Language.TYPESCRIPT,
    )
    harness = PrEdgeHarness(world, lister=ts_lister)

    harness.run()

    row = harness.rows()[1]
    assert row.status is PrEdgeStatus.OK
    assert (row.churn_total, row.churn_between, row.boundary_delta) == (1, 1, 1)
    assert row.touched_modules == ("packages/ui",)
    assert row.creates_or_removes_module is False


def test_unresolved_imports_are_counted_and_do_not_fail_the_pull_request(tmp_path: Path) -> None:
    change = {
        "packages/ui/src/button.ts": (
            'import { x } from "../../core/src/index";\nimport { y } from "@acme/missing/deep";\n'
        )
    }
    world = _small_world(
        tmp_path,
        _TS_BASE,
        change,
        [("packages/ui/src/button.ts", FileStatus.MODIFIED, None)],
        Language.TYPESCRIPT,
    )
    harness = PrEdgeHarness(world, lister=RegexImportLister())

    harness.run()

    row = harness.rows()[1]
    assert row.status is PrEdgeStatus.OK
    assert row.churn_total == 1
    assert row.unresolved is not None
    assert row.unresolved >= 1
