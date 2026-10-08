"""``revarq-aggregate-module-windows`` de ponta a ponta, com o ``Container`` real.

Grava as tabelas de entrada (snapshots, módulos, arestas, PRs) com cada adaptador de storage e
roda o comando. Confere as linhas, a regra de validação, a retomada e que csv e sqlite, e um e
quatro threads, geram os mesmos dados. Não toca rede, git nem o GitHub.

Não cobre: as tabelas de entrada produzidas pelas etapas reais (cada uma tem o seu e2e).
"""

from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.modules import MODULES_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
)
from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.cli.aggregate_module_windows import main
from revarq.domain.models.member import Member
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind
from revarq.domain.validation.module_window_complete import ModuleWindowComplete
from revarq.factories.storage_factory import StorageFactory
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import pull_request_record, repository, snapshot_row
from tests.fakes.module_builders import module_row
from tests.fakes.pr_edge_builders import failed_pr_edge_row, pr_edge_row
from tests.fakes.snapshot_edge_builders import edge_row, module_count_row

_MEMBER = Member.P5
_REPOS = ("acme/a", "acme/b", "acme/c")
_WINDOWS = (1, 2, 4)


def _edges(full_name: str) -> list[Any]:
    def between(window: int, tag: str) -> Any:
        return edge_row(
            f"m1/{tag}.py",
            f"m2/{tag}.py",
            full_name,
            window,
            source_module="m1",
            target_module="m2",
            kind=SnapshotEdgeKind.BETWEEN,
        )

    return [between(1, "x"), between(2, "x"), between(2, "y"), between(4, "z")]


class _Run:
    def __init__(self, directory: Path, adapter: str, monkeypatch: pytest.MonkeyPatch) -> None:
        directory.mkdir()
        self.config = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        self.backend = StorageFactory().create(adapter, self.config.run.data_dir)
        self._populate()

    def _write(self, schema: Schema[Any], records: list[Any]) -> None:
        self.backend.writer(schema, _MEMBER.value).overwrite(records)

    def _populate(self) -> None:
        self._write(REPOS_SCHEMA, [repository(name, member=_MEMBER) for name in _REPOS])
        withdata = _REPOS[:2]
        self._write(
            SNAPSHOTS_SCHEMA, [snapshot_row(w, name) for name in withdata for w in _WINDOWS]
        )
        self._write(
            MODULES_SCHEMA, [module_row(m, n, root=m) for n in withdata for m in ("m1", "m2")]
        )
        self._write(
            SNAPSHOT_MODULES_SCHEMA,
            [
                module_count_row(m, 1, n, w)
                for n in withdata
                for w in _WINDOWS
                for m in ("m1", "m2")
            ],
        )
        self._write(SNAPSHOT_EDGES_SCHEMA, [e for name in withdata for e in _edges(name)])
        self._write(
            PULL_REQUESTS_SCHEMA,
            [pull_request_record(pr, "acme/a", fixed_window=2) for pr in (1, 2, 3)],
        )
        self._write(
            PR_EDGES_SCHEMA,
            [
                pr_edge_row(1, "acme/a", touched_modules=("m1",)),
                pr_edge_row(2, "acme/a", touched_modules=("m1", "m2")),
                failed_pr_edge_row(3, "acme/a"),
            ],
        )

    def command(self, *options: str) -> int:
        return main(["--config", str(self.config_file), *options])

    def rows(self) -> list[tuple[str, ...]]:
        records = self.backend.reader(MODULE_WINDOWS_SCHEMA, _MEMBER.value).read_all()
        return sorted(tuple(MODULE_WINDOWS_SCHEMA.encode(r).values()) for r in records)


@pytest.fixture
def isolate_container(monkeypatch: pytest.MonkeyPatch) -> None:
    from revarq.factories.container import Container  # noqa: PLC0415

    monkeypatch.setattr("revarq.cli.common.Container", lambda loaded: Container(loaded, {}))


def _new(tmp_path: Path, name: str, adapter: str, monkeypatch: pytest.MonkeyPatch) -> _Run:
    return _Run(tmp_path / name, adapter, monkeypatch)


@pytest.fixture(params=["csv", "sqlite"])
def finished(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    isolate_container: None,
) -> _Run:
    run = _new(tmp_path, request.param, request.param, monkeypatch)
    assert run.command() == 0
    return run


def test_every_module_and_window_with_a_snapshot_gets_a_row(finished: _Run) -> None:
    records = finished.backend.reader(MODULE_WINDOWS_SCHEMA, _MEMBER.value).read_all()

    keys = sorted((r.repo_id.value, r.module, r.window) for r in records)
    assert keys == [
        (name, module, window)
        for name in ("acme__a", "acme__b")
        for module in ("m1", "m2")
        for window in _WINDOWS
    ]


def test_the_values_follow_the_snapshots_and_skip_the_window_without_one(finished: _Run) -> None:
    records = finished.backend.reader(MODULE_WINDOWS_SCHEMA, _MEMBER.value).read_all()
    by_key = {(r.repo_id.value, r.module, r.window): r for r in records}

    first = by_key[("acme__a", "m1", 1)]
    assert (first.boundary, first.previous_window, first.relative_growth) == (1, None, None)
    second = by_key[("acme__a", "m1", 2)]
    assert (second.boundary, second.absolute_growth, second.relative_growth) == (2, 1, 1.0)
    jump = by_key[("acme__a", "m2", 4)]
    assert (jump.previous_window, jump.boundary, jump.absolute_growth) == (2, 1, -1)
    assert jump.growth_per_30_days == pytest.approx(-0.5)
    assert (second.prs_touching, second.prs_ok_in_window, second.prs_in_window) == (2, 2, 3)
    assert by_key[("acme__a", "m2", 2)].prs_touching == 1
    assert by_key[("acme__b", "m1", 2)].prs_in_window == 0


def test_the_stored_rows_pass_the_validation_rule(finished: _Run) -> None:
    loaded = CsvContractLoader(finished.backend).load(_MEMBER, frozenset())

    assert loaded.violations == ()
    assert ModuleWindowComplete().check(loaded.dataset) == []


def test_running_again_skips_and_forcing_changes_nothing(finished: _Run) -> None:
    before = finished.rows()

    assert finished.command() == 0
    assert finished.rows() == before
    assert finished.command("--force") == 0
    assert finished.rows() == before


def test_only_limits_the_run_to_one_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolate_container: None
) -> None:
    run = _new(tmp_path, "only", "csv", monkeypatch)

    assert run.command("--only", "acme__b") == 0

    assert {row[0] for row in run.rows()} == {"acme__b"}


def test_both_adapters_and_any_number_of_jobs_give_the_same_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolate_container: None
) -> None:
    results = []
    for name, adapter, jobs in (("a", "csv", "1"), ("b", "sqlite", "1"), ("c", "sqlite", "4")):
        run = _new(tmp_path, name, adapter, monkeypatch)
        assert run.command("--jobs", jobs) == 0
        results.append(run.rows())

    assert results[0]
    assert results[1] == results[0]
    assert results[2] == results[0]


def test_a_repository_with_an_inconsistent_layout_fails_only_its_unit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, isolate_container: None
) -> None:
    run = _new(tmp_path, "broken", "csv", monkeypatch)
    modules = run.backend.reader(MODULES_SCHEMA, _MEMBER.value).read_all()
    run._write(MODULES_SCHEMA, [*modules, module_row("m3", "acme/b", root="m3")])

    assert run.command() == 1

    assert {row[0] for row in run.rows()} == {"acme__a"}
