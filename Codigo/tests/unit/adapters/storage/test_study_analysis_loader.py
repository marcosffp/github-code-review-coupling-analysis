from collections.abc import Callable
from pathlib import Path

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.adapters.storage.study_analysis_loader import StudyAnalysisLoader
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from tests.fakes.pr_edge_builders import failed_pr_edge_row, pr_edge_row
from tests.fakes.sar_builders import module_window_sar_row, sar_row

_SUFFIX = "consolidado"
_FACTORIES: dict[str, Callable[[Path], StorageBackend]] = {
    "csv": CsvStorageBackend,
    "sqlite": SqliteStorageBackend,
}


@pytest.fixture(params=sorted(_FACTORIES))
def backend(request: pytest.FixtureRequest, tmp_path: Path) -> StorageBackend:
    return _FACTORIES[request.param](tmp_path)


def test_loads_the_three_tables_from_any_backend(backend: StorageBackend) -> None:
    backend.writer(PULL_REQUEST_SAR_SCHEMA, _SUFFIX).overwrite(
        [sar_row(1, "o/r"), sar_row(2, "o/r", language=Language.TYPESCRIPT)]
    )
    backend.writer(PR_EDGES_SCHEMA, _SUFFIX).overwrite(
        [pr_edge_row(1, "o/r"), failed_pr_edge_row(2, "o/r")]
    )
    backend.writer(MODULE_WINDOW_SAR_SCHEMA, _SUFFIX).overwrite([module_window_sar_row()])

    data = StudyAnalysisLoader(backend, _SUFFIX).load()

    assert [row.pr_id for row in data.pull_requests] == [1, 2]
    assert len(data.pr_edges) == 2
    assert [unit.module for unit in data.module_windows] == ["core"]
    assert data.languages() == (Language.PYTHON, Language.TYPESCRIPT)
    assert list(data.ok_edges()) == [("o__r", 1)]


def test_absent_tables_come_back_empty_and_each_analysis_demands_its_own(
    backend: StorageBackend,
) -> None:
    data = StudyAnalysisLoader(backend, _SUFFIX).load()

    assert (data.pull_requests, data.pr_edges, data.module_windows) == ((), (), ())
    with pytest.raises(ContractViolation, match="metricas_pr_sar"):
        data.require_pull_requests()
    with pytest.raises(ContractViolation, match="metricas_modulo_janela"):
        data.require_module_windows()
    with pytest.raises(ContractViolation, match="pr_arestas"):
        data.ok_edges()
