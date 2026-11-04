"""``revarq-collect-snapshots`` de ponta a ponta, com o ``Container`` real e fontes falsas.

Roda nos dois adaptadores de armazenamento, confere a retomada, o ``--force``, que ``jobs=1`` e
``jobs=4`` gravam o mesmo conteúdo, que o SQLite e o CSV exportam os mesmos bytes, a consolidação e
o erro claro quando ``study.window_end`` falta.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.cli.collect_snapshots import main as collect_snapshots
from revarq.cli.consolidate import main as consolidate
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.factories.container import CONSOLIDATED_SUFFIX
from tests.e2e.census_run import CensusRun
from tests.e2e.world import build_census_world
from tests.fakes.fake_snapshot_source import FakeWindowCommitSource

_STUDY = '\n[study]\nwindow_end = "2024-03-31"\nwindow_count = 3\n'
_END_2 = datetime(2024, 3, 1, tzinfo=UTC)  # 2024-04-01 menos 2 x 30 dias


def _histories(run: CensusRun) -> dict[RepoId, list[CommitPoint]]:
    return {
        repo.repo_id: [
            CommitPoint(Sha(str(index) * 40), _END_2 - timedelta(days=10 * index)),
            CommitPoint(Sha("f" * 40), _END_2 + timedelta(days=3)),
        ]
        for index, repo in enumerate(run.repos, start=1)
    }


def _run(
    directory: Path, adapter: str, *, study: bool = True
) -> tuple[CensusRun, FakeWindowCommitSource]:
    run = CensusRun(directory, adapter, world=build_census_world())
    if study:
        run.config_file.write_text(run.config_file.read_text(encoding="utf-8") + _STUDY)
    source = FakeWindowCommitSource(_histories(run))
    overrides = replace(run.world.overrides, window_commits=source)
    run.world = replace(run.world, overrides=overrides)
    return run, source


@pytest.fixture(params=("csv", "sqlite"))
def adapter(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def _rows(run: CensusRun) -> list[SnapshotRecord]:
    return run.records(SNAPSHOTS_SCHEMA)


def test_collects_one_row_per_repository_and_window(adapter: str, tmp_path: Path) -> None:
    run, source = _run(tmp_path / "run", adapter)

    assert run.run([collect_snapshots]) == [0]

    rows = _rows(run)
    assert len(rows) == len(run.repos) * 3
    assert {row.window for row in rows} == {1, 2, 3}
    first = next(row for row in rows if row.repo_id == run.repos[0].repo_id and row.window == 3)
    assert first.sha == Sha("f" * 40)
    assert len(source.calls) == len(rows)


def test_resume_does_not_ask_again_and_force_does(adapter: str, tmp_path: Path) -> None:
    run, source = _run(tmp_path / "run", adapter)
    run.run([collect_snapshots])
    asked = len(source.calls)

    assert run.run([collect_snapshots]) == [0]
    assert len(source.calls) == asked

    assert run.run([collect_snapshots], "--force") == [0]
    assert len(source.calls) == 2 * asked
    assert len(_rows(run)) == asked


def test_only_collects_the_chosen_repository(adapter: str, tmp_path: Path) -> None:
    run, _ = _run(tmp_path / "run", adapter)
    chosen = run.repos[1].repo_id

    run.run([collect_snapshots], "--only", chosen.value)

    assert {row.repo_id for row in _rows(run)} == {chosen}


def test_jobs_one_and_four_export_the_same_bytes(adapter: str, tmp_path: Path) -> None:
    serial, _ = _run(tmp_path / "serial", adapter)
    parallel, _ = _run(tmp_path / "parallel", adapter)
    serial.run([collect_snapshots], "--jobs", "1")
    parallel.run([collect_snapshots], "--jobs", "4")

    assert serial.export() == parallel.export()
    assert any(name.startswith("snapshots_") for name in serial.exported())


def test_csv_and_sqlite_export_the_same_bytes(tmp_path: Path) -> None:
    exports = []
    for adapter in ("csv", "sqlite"):
        run, _ = _run(tmp_path / adapter, adapter)
        run.run([collect_snapshots])
        exports.append(
            {name: data for name, data in run.export().items() if name.startswith("snapshots_")}
        )

    assert exports[0] == exports[1]
    assert exports[0]


def test_the_consolidation_keeps_the_snapshots(adapter: str, tmp_path: Path) -> None:
    run, _ = _run(tmp_path / "run", adapter)
    run.run([collect_snapshots])

    assert run.run([consolidate]) == [0]

    consolidated = run.backend.reader(SNAPSHOTS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert len(consolidated) == len(run.repos) * 3


def test_validation_accepts_the_collected_snapshots(adapter: str, tmp_path: Path) -> None:
    from revarq.cli.validate import main as validate  # noqa: PLC0415

    run, _ = _run(tmp_path / "run", adapter)
    run.run([collect_snapshots])

    run.run([validate])

    assert "snapshots_cover_the_grid" not in run.validation_report()


def test_validation_flags_a_repository_missing_from_the_snapshots(
    adapter: str, tmp_path: Path
) -> None:
    from revarq.cli.validate import main as validate  # noqa: PLC0415

    run, _ = _run(tmp_path / "run", adapter)
    kept = run.repos[0].repo_id
    run.run([collect_snapshots], "--only", kept.value)

    run.run([validate])

    report = run.validation_report()
    assert "[snapshots_cover_the_grid]" in report
    assert f"{run.repos[1].repo_id.value}@W01" in report


def test_without_window_end_the_command_stops_with_a_clear_configuration_error(
    adapter: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run, source = _run(tmp_path / "run", adapter, study=False)

    assert run.run([collect_snapshots]) == [2]

    assert "study.window_end is required" in capsys.readouterr().err
    assert source.calls == []


def test_calendar_mode_collects_the_fifteen_snapshots_of_the_v13_document(
    adapter: str, tmp_path: Path
) -> None:
    run, source = _run(tmp_path / "run", adapter, study=False)
    run.config_file.write_text(
        run.config_file.read_text(encoding="utf-8")
        + '\n[study]\nwindow_end = "2026-10-23"\nsnapshot_grid = "calendar"\n'
    )

    assert run.run([collect_snapshots]) == [0]

    rows = _rows(run)
    assert len(rows) == len(run.repos) * 15
    assert {row.window for row in rows} == set(range(1, 16))
    first = datetime(2023, 6, 30, 23, 59, 59, tzinfo=UTC)  # um segundo antes de T_0
    last = datetime(2026, 10, 23, 23, 59, 59, tzinfo=UTC)  # um segundo antes do corte
    moments = {row.window: row.window_end for row in rows}
    assert moments[1] == first
    assert moments[15] == last
    assert {moment for _, moment in source.calls} >= {first, last}
