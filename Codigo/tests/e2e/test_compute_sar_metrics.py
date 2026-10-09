"""``compute-metrics`` com as tabelas novas: ambos os adaptadores e ``jobs`` 1 e 4."""

from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.cli.compute_metrics import main as compute_metrics
from revarq.domain.models.review_state import ReviewState
from revarq.factories.container import CONSOLIDATED_SUFFIX
from revarq.factories.storage_factory import StorageFactory
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import pull_request_record, releases, repository
from tests.fakes.detail_builders import review_row
from tests.fakes.module_window_builders import module_window_row
from tests.fakes.pr_edge_builders import pr_edge_row


def _populate(backend: StorageBackend) -> None:
    def write(schema: Schema[Any], records: list[Any]) -> None:
        backend.writer(schema, CONSOLIDATED_SUFFIX).overwrite(records)

    write(REPOS_SCHEMA, [repository("o/r")])
    write(RELEASES_SCHEMA, list(releases(2)))
    write(
        PULL_REQUESTS_SCHEMA,
        [
            pull_request_record(1, fixed_window=2, reviewer_count=0, discussed_files=0),
            pull_request_record(2, fixed_window=2, reviewer_count=2, comment_count=4),
            pull_request_record(3, fixed_window=3, reviewer_count=1, comment_count=2),
            pull_request_record(4, fixed_window=3, reviewer_count=3, comment_count=7),
        ],
    )
    write(REVIEWS_SCHEMA, [review_row(2, state=ReviewState.CHANGES_REQUESTED)])
    write(PR_EDGES_SCHEMA, [pr_edge_row(i, touched_modules=("core",)) for i in (1, 2, 3, 4)])
    write(MODULE_WINDOWS_SCHEMA, [module_window_row("core", 2), module_window_row("core", 3)])


def _run(
    directory: Path, adapter: str, jobs: int, *, window_end: str | None
) -> tuple[StorageBackend, int]:
    directory.mkdir()
    config = build_app_config(directory, adapter=adapter, window_end=window_end)
    backend = StorageFactory().create(config.storage.adapter, config.run.data_dir)
    _populate(backend)
    code = compute_metrics(["--config", str(directory / "revarq.toml"), "--jobs", str(jobs)])
    return backend, code


def _cells(backend: StorageBackend, schema: Schema[Any]) -> list[tuple[str, ...]]:
    records = backend.reader(schema, CONSOLIDATED_SUFFIX).read_all()
    return [tuple(schema.encode(record).values()) for record in records]


@pytest.mark.parametrize("adapter", ["csv", "sqlite"])
def test_the_new_tables_are_written_next_to_the_legacy_ones(adapter: str, tmp_path: Path) -> None:
    backend, code = _run(tmp_path / adapter, adapter, 1, window_end="2024-12-31")

    assert code == 0
    sar = backend.reader(PULL_REQUEST_SAR_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert [row.pr_id for row in sar] == [1, 2, 3, 4]
    assert all(row.sar_residual is not None for row in sar)
    assert sar[1].changes_requested_count == 1
    windows = backend.reader(MODULE_WINDOW_SAR_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert [(w.module, w.window, w.prs_count) for w in windows] == [("core", 2, 2), ("core", 3, 2)]
    assert backend.reader(PULL_REQUEST_METRICS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()


@pytest.mark.parametrize("adapter", ["csv", "sqlite"])
def test_without_study_the_new_tables_are_skipped_and_the_legacy_ones_stay(
    adapter: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    backend, code = _run(tmp_path / adapter, adapter, 1, window_end=None)

    assert code == 0
    assert backend.reader(PULL_REQUEST_SAR_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == []
    assert backend.reader(MODULE_WINDOW_SAR_SCHEMA, CONSOLIDATED_SUFFIX).read_all() == []
    assert backend.reader(PULL_REQUEST_METRICS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()


@pytest.mark.parametrize("adapter", ["csv", "sqlite"])
def test_four_jobs_write_the_same_rows_as_one(adapter: str, tmp_path: Path) -> None:
    serial, _ = _run(tmp_path / "serial", adapter, 1, window_end="2024-12-31")
    parallel, _ = _run(tmp_path / "parallel", adapter, 4, window_end="2024-12-31")

    for schema in (PULL_REQUEST_SAR_SCHEMA, MODULE_WINDOW_SAR_SCHEMA):
        assert _cells(serial, schema) == _cells(parallel, schema)
        assert _cells(serial, schema)
