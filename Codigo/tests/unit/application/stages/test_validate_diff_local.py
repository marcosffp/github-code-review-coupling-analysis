import csv
import io
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import pytest

from revarq.domain.errors import PermanentError
from revarq.domain.models.diff_local_record import DiffLocalRecord, DiffLocalStatus
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.pull_request_file_record import PullRequestFileRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.size_band import SizeBand
from revarq.domain.rules.merge_method import MergeMethod
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.diff_local_gate import DiffLocalGate
from revarq.domain.validation.violation import Violation
from revarq.ports.snapshot_tree import SnapshotTree
from tests.fakes.contract_builders import pull_request_record, release_date
from tests.fakes.detail_builders import file_row
from tests.fakes.diff_local_harness import DiffLocalHarness
from tests.fakes.git_repository import commit_files, init_repository, needs_git
from tests.fakes.pr_edge_builders import pr_edge_row
from tests.fakes.pr_edge_world import MISSING_PARENT, PrEdgeWorld, build_pr_edge_world

pytestmark = needs_git

_FAILING = 10
# (arestas locais, churn) à mão para os PRs 1 a 8 do mundo de pr_edge_world
_EDGES = {1: (1, 1), 2: (1, 1), 3: (1, 1), 4: (0, 0), 5: (2, 2), 6: (2, 2), 7: (2, 2), 8: (1, 1)}


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> PrEdgeWorld:
    return build_pr_edge_world(tmp_path_factory.mktemp("diff_local"))


@pytest.fixture(scope="module")
def clean(world: PrEdgeWorld) -> DiffLocalHarness:
    """Uma única execução completa e sem divergência, compartilhada pelos testes de leitura."""
    harness = DiffLocalHarness([world])
    harness.summary = harness.run()  # type: ignore[attr-defined]
    return harness


class _NoRenames:
    def renames(self, repo_dir: Path, parent: str, merge: str) -> Mapping[str, str]:
        return {}


class _FailingRenames:
    def renames(self, repo_dir: Path, parent: str, merge: str) -> Mapping[str, str]:
        raise PermanentError("git cannot answer")


class _CountingRenames:
    def __init__(self) -> None:
        self.calls = 0

    def renames(self, repo_dir: Path, parent: str, merge: str) -> Mapping[str, str]:
        self.calls += 1
        return {}


def _prs(world: PrEdgeWorld, *numbers: int) -> list[PullRequestRecord]:
    return [pr for pr in world.pull_requests if pr.pr_id in numbers]


def _two_repos(first: PrEdgeWorld, second: PrEdgeWorld) -> list[PullRequestRecord]:
    return _prs(first, 1, 2, 3, 4) + _prs(second, 1, 2, 3, 4)


def _measured(harness: DiffLocalHarness) -> dict[int, DiffLocalRecord]:
    return {pr: row for (_, pr), row in harness.by_pr().items()}


def test_every_sampled_pull_request_agrees_totally_with_the_full_extraction(
    world: PrEdgeWorld, clean: DiffLocalHarness
) -> None:
    rows = _measured(clean)
    assert sorted(rows) == [1, 2, 3, 4, 5, 6, 7, 8, _FAILING]
    for pr_id, (edges, churn) in _EDGES.items():
        row = rows[pr_id]
        assert row.status is DiffLocalStatus.OK, pr_id
        assert (row.local_edges, row.full_edges) == (edges, edges), pr_id
        assert (row.only_local, row.only_full, row.agreement) == (0, 0, 1.0), pr_id
        assert (row.local_churn, row.full_churn, row.outside_diff_edges) == (churn, churn, 0)
        assert row.file_list_matches is True, pr_id
        assert row.merge_method is MergeMethod.SQUASH
    assert clean.summary.completed == ()  # type: ignore[attr-defined]
    assert clean.summary.failed == (world.repo.value,)  # type: ignore[attr-defined]


def test_a_pull_request_that_cannot_be_checked_out_fails_alone(
    world: PrEdgeWorld, clean: DiffLocalHarness
) -> None:
    harness = clean
    failed = _measured(harness)[_FAILING]
    assert failed.status is DiffLocalStatus.FAILURE
    assert MISSING_PARENT.value in (failed.reason or "")
    assert failed.agreement is None
    assert harness.status_of(world.repo) is ProgressStatus.FAILURE
    assert [unit for unit, _ in harness.logger.failures] == [world.repo.value]
    assert sum(row.status is DiffLocalStatus.OK for row in harness.rows.read_all()) == 8


def test_a_pull_request_without_a_successful_pr_arestas_row_is_not_sampled(
    clean: DiffLocalHarness,
) -> None:
    assert 9 not in _measured(clean)  # só mexe em arquivo de teste: sem arquivo de produção


def test_a_disagreement_is_counted_on_both_sides(world: PrEdgeWorld) -> None:
    def blind_to_the_new_edge(commit: str, edges: set[FileEdge]) -> set[FileEdge]:
        return {
            edge
            for edge in edges
            if edge != FileEdge("src/pkg/api/views.py", "src/pkg/db/models.py")
        }

    harness = DiffLocalHarness(
        [world], transform=blind_to_the_new_edge, pull_requests=_prs(world, 1, 3)
    )

    harness.run()

    row = _measured(harness)[1]
    assert (row.local_edges, row.full_edges) == (1, 0)
    assert (row.only_local, row.only_full, row.agreement) == (1, 0, 0.0)
    assert (row.local_churn, row.full_churn) == (1, 0)
    assert _measured(harness)[3].agreement == 1.0


def test_an_edge_that_only_the_full_extraction_sees_is_only_full(world: PrEdgeWorld) -> None:
    extra = FileEdge("src/pkg/core.py", "src/pkg/db/models.py")

    def sees_one_more(commit: str, edges: set[FileEdge]) -> set[FileEdge]:
        return {*edges, extra}

    harness = DiffLocalHarness([world], transform=sees_one_more, pull_requests=_prs(world, 4))

    harness.run()

    row = _measured(harness)[4]  # PR 4 altera core.py e não tem aresta local
    assert (row.local_edges, row.full_edges, row.only_full) == (0, 2, 2)
    assert row.agreement == 0.0
    assert row.outside_diff_edges == 0  # a mesma aresta nos dois commits não mudou


def test_the_sample_is_stratified_by_window_and_size_and_reproducible(world: PrEdgeWorld) -> None:
    changed = []
    for index, pr in enumerate(world.pull_requests):
        if pr.pr_id == _FAILING:
            changed.append(pr)
            continue
        window = 1 + index % 2
        lines = 10 if index < 4 else 900
        changed.append(replace(pr, fixed_window=window, changed_lines=lines))

    first = DiffLocalHarness([world], size=4, pull_requests=changed)
    second = DiffLocalHarness([world], size=4, pull_requests=list(reversed(changed)))
    first.run()
    second.run()

    chosen = sorted(_measured(first))
    assert chosen == sorted(_measured(second))
    assert len(chosen) == 4
    by_stratum = {(row.fixed_window, row.size_band) for row in first.rows.read_all()}
    assert len(by_stratum) == 4  # quatro estratos (2 janelas x 2 faixas), um PR de cada
    assert by_stratum == {(w, b) for w in (1, 2) for b in (SizeBand.SMALL, SizeBand.LARGE)}


def test_another_seed_picks_another_sample(world: PrEdgeWorld) -> None:
    picks = set()
    for seed in (42, 43, 44, 45):
        harness = DiffLocalHarness(
            [world], size=2, seed=seed, pull_requests=_prs(world, *range(1, 9))
        )
        harness.run()
        picks.add(tuple(sorted(_measured(harness))))

    assert len(picks) > 1


def test_a_file_list_that_differs_from_the_pull_request_list_is_flagged(
    world: PrEdgeWorld,
) -> None:
    files = [row for row in world.files if row.pr_id != 4]
    files.append(file_row(4, "src/pkg/outro.py", "acme/lib", module="x"))

    harness = DiffLocalHarness([world], files=files, pull_requests=_prs(world, 3, 4))
    harness.run()

    row = _measured(harness)[4]
    assert row.file_list_matches is False
    assert (row.diff_files, row.pr_files) == (1, 1)  # core.py no diff, outro.py no PR
    assert _measured(harness)[3].file_list_matches is True


def test_a_renamed_file_counts_both_paths_in_the_pull_request_list(
    clean: DiffLocalHarness,
) -> None:
    row = _measured(clean)[5]
    assert (row.diff_files, row.pr_files, row.file_list_matches) == (2, 2, True)


def _without_previous_paths(world: PrEdgeWorld) -> list[PullRequestFileRecord]:
    """``pr_arquivos`` como vem do GraphQL: sem ``caminho_anterior``."""
    return [replace(row, previous_path=None) for row in world.files]


def test_a_renamed_file_without_previous_path_gets_it_from_git_for_the_list_check(
    world: PrEdgeWorld,
) -> None:
    harness = DiffLocalHarness(
        [world], files=_without_previous_paths(world), pull_requests=_prs(world, 4, 5)
    )

    harness.run()

    row = _measured(harness)[5]
    assert (row.diff_files, row.pr_files, row.file_list_matches) == (2, 2, True)
    assert _measured(harness)[4].file_list_matches is True


def test_the_local_edges_of_a_rename_without_previous_path_include_the_old_file(
    world: PrEdgeWorld,
) -> None:
    harness = DiffLocalHarness(
        [world], files=_without_previous_paths(world), pull_requests=_prs(world, 5)
    )

    harness.run()

    row = _measured(harness)[5]
    assert (row.local_edges, row.local_churn) == _EDGES[5]


def test_a_rename_that_git_does_not_detect_leaves_the_list_check_false(
    world: PrEdgeWorld,
) -> None:
    harness = DiffLocalHarness(
        [world],
        files=_without_previous_paths(world),
        pull_requests=_prs(world, 5),
        renames=_NoRenames(),
    )

    harness.run()

    row = _measured(harness)[5]
    assert (row.diff_files, row.pr_files, row.file_list_matches) == (2, 1, False)


def test_a_pull_request_whose_renames_git_cannot_answer_is_a_failed_row(
    world: PrEdgeWorld,
) -> None:
    harness = DiffLocalHarness(
        [world],
        files=_without_previous_paths(world),
        pull_requests=_prs(world, 4, 5),
        renames=_FailingRenames(),
    )

    harness.run()

    measured = _measured(harness)
    assert measured[5].status is DiffLocalStatus.FAILURE
    assert measured[5].reason is not None
    assert "git cannot answer" in measured[5].reason
    assert measured[4].status is DiffLocalStatus.OK


def test_git_is_not_asked_when_the_pull_request_has_no_rename(world: PrEdgeWorld) -> None:
    spy = _CountingRenames()
    harness = DiffLocalHarness(
        [world], files=_without_previous_paths(world), pull_requests=_prs(world, 4), renames=spy
    )

    harness.run()

    assert spy.calls == 0


def test_the_merge_method_of_the_pull_request_is_recorded(world: PrEdgeWorld) -> None:
    prs = [
        replace(pr, merge_method=MergeMethod.MERGE) if pr.pr_id == 2 else pr
        for pr in world.pull_requests
    ]

    harness = DiffLocalHarness([world], pull_requests=[pr for pr in prs if pr.pr_id in {1, 2}])
    harness.run()

    assert _measured(harness)[2].merge_method is MergeMethod.MERGE
    assert _measured(harness)[1].merge_method is MergeMethod.SQUASH


def test_a_repository_with_no_sampled_pull_request_is_not_a_unit(world: PrEdgeWorld) -> None:
    harness = DiffLocalHarness([world], edge_rows=[])

    summary = harness.run()

    assert (summary.completed, summary.skipped, summary.failed) == ((), (), ())
    assert harness.rows.read_all() == []
    assert harness.summaries == []
    assert harness.status_of(world.repo) is None


def test_the_resume_skips_repositories_already_ok(world: PrEdgeWorld) -> None:
    harness = DiffLocalHarness([world], pull_requests=_prs(world, 1, 2))

    first = harness.run()
    checkouts = len(harness.checkout.checked_out)
    second = harness.run()

    assert first.completed == (world.repo.value,)
    assert second.skipped == (world.repo.value,)
    assert second.completed == ()
    assert len(harness.checkout.checked_out) == checkouts
    forced = harness.run(force=True)
    assert forced.completed == (world.repo.value,)
    assert len(harness.checkout.checked_out) > checkouts


def test_only_selects_a_repository_but_not_the_sample(world: PrEdgeWorld, tmp_path: Path) -> None:
    other = build_pr_edge_world(tmp_path, "app")
    both = DiffLocalHarness([world, other], size=3, pull_requests=_two_repos(world, other))
    both.run()
    expected = {row.pr_id for row in both.rows.read_all() if row.repo_id == other.repo}

    only = DiffLocalHarness([world, other], size=3, pull_requests=_two_repos(world, other))
    only.run(only=frozenset({other.repo}))

    assert {row.repo_id for row in only.rows.read_all()} == {other.repo}
    assert {row.pr_id for row in only.rows.read_all()} == expected


def test_jobs_do_not_change_the_rows(world: PrEdgeWorld, tmp_path: Path) -> None:
    other = build_pr_edge_world(tmp_path, "app")
    serial = DiffLocalHarness([world, other], size=4, pull_requests=_two_repos(world, other))
    parallel = DiffLocalHarness([world, other], size=4, pull_requests=_two_repos(world, other))

    serial.run(jobs=1)
    parallel.run(jobs=2)

    key = lambda row: (row.repo_id.value, row.pr_id)  # noqa: E731
    assert sorted(serial.rows.read_all(), key=key) == sorted(parallel.rows.read_all(), key=key)
    assert serial.summaries == parallel.summaries


def test_the_language_summary_is_written_after_the_run(
    world: PrEdgeWorld, clean: DiffLocalHarness
) -> None:
    [text] = clean.summaries
    rows = list(csv.DictReader(io.StringIO(text)))
    assert [(row["escopo"], row["nome"]) for row in rows] == [
        ("linguagem", "python"),
        ("repositorio", world.repo.value),
    ]
    assert rows[0]["prs_sorteados"] == "9"
    assert rows[0]["prs_medidos"] == "8"
    assert rows[0]["concordancia_media"] == "1.0000"


def test_the_gate_passes_on_a_clean_run_and_fails_when_the_extraction_disagrees(
    world: PrEdgeWorld, clean: DiffLocalHarness
) -> None:
    def blind(commit: str, edges: set[FileEdge]) -> set[FileEdge]:
        return set()

    blinded = DiffLocalHarness([world], transform=blind, pull_requests=_prs(world, 1, 2, 5))
    blinded.run()

    assert _gate(clean) == []
    assert [violation.key for violation in _gate(blinded)] == ["python"]


def _gate(harness: DiffLocalHarness) -> list[Violation]:
    dataset = ContractDataset(
        repositories=(),
        releases=(),
        pull_requests=(),
        edges=(),
        couplings=(),
        deltas=(),
        diff_local=tuple(harness.rows.read_all()),
    )
    return list(DiffLocalGate(0.95).check(dataset))


# --- uma aresta que muda fora dos arquivos do diff (a falha do Java no piloto) ---------------

_API = "src/pkg/api/views.py"
_MODELS = "src/pkg/db/models.py"


def _outside_world(directory: Path) -> tuple[PrEdgeWorld, FrozenLayout]:
    repo_dir = init_repository(directory / "repo")
    base = commit_files(
        repo_dir,
        {
            "src/pkg/__init__.py": "",
            "src/pkg/api/__init__.py": "",
            _API: "from pkg.db import models\n",
            "src/pkg/db/__init__.py": "",
            _MODELS: "",
        },
        "base",
    )
    merge = commit_files(repo_dir, {_MODELS: None}, "remove models")
    repo = RepoId("acme", "gone")
    pr = pull_request_record(
        1,
        "acme/gone",
        parent_sha=Sha(base),
        merge_commit_sha=Sha(merge),
        merged_at=release_date(0),
        created_at=release_date(0),
        fixed_window=1,
    )
    rows = (file_row(1, _MODELS, "acme/gone", status=FileStatus.REMOVED, module="x"),)
    layout = FrozenLayout(
        Language.PYTHON,
        ("src/pkg",),
        (
            FrozenModule("pkg.api", "src/pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
            FrozenModule("pkg.db", "src/pkg/db", ModuleRule.PYTHON_SUBPACKAGE),
        ),
    )
    tree = SnapshotTree(24, Sha(merge), repo_dir, (_API,))
    world = PrEdgeWorld(repo, Language.PYTHON, repo_dir, tree, (base, merge), (pr,), rows)
    return world, layout


def test_an_edge_that_changes_outside_the_changed_files_is_reported(tmp_path: Path) -> None:
    world, layout = _outside_world(tmp_path)
    harness = DiffLocalHarness(
        [world],
        layouts={world.repo: layout},
        edge_rows=[pr_edge_row(1, "acme/gone")],
    )

    harness.run()

    [row] = harness.rows.read_all()
    # models.py foi removido: views.py (não alterado) perde a aresta para ele e passa a apontar
    # para o pacote (db/__init__.py): duas arestas mudam com a origem fora do diff
    assert row.status is DiffLocalStatus.OK
    assert (row.local_edges, row.full_edges, row.agreement) == (0, 0, 1.0)
    assert row.outside_diff_edges == 2
    assert [violation.key for violation in _gate(harness)] == ["acme__gone#1"]


def test_a_repository_without_a_frozen_layout_fails_as_a_unit(world: PrEdgeWorld) -> None:
    harness = DiffLocalHarness([world], layouts={}, pull_requests=_prs(world, 1))

    summary = harness.run()

    assert summary.failed == (world.repo.value,)
    assert harness.rows.read_all() == []
    assert harness.status_of(world.repo) is ProgressStatus.FAILURE
    assert "no frozen module layout" in harness.logger.failures[0][1]
