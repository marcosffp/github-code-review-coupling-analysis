from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.analysis_loader import AnalysisLoader
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.repository_status import RepositoryStatus
from tests.fakes.analysis_builders import pr_metrics, release_metrics_record
from tests.fakes.contract_builders import pull_request_record, repo, repository

_SUFFIX = "consolidado"


def _write(backend: CsvStorageBackend, schema: Schema[Any], records: list[Any]) -> None:
    backend.writer(schema, _SUFFIX).overwrite(records)


def _write_all(backend: CsvStorageBackend) -> None:
    _write(
        backend,
        REPOS_SCHEMA,
        [
            repository("o/p", language=Language.PYTHON),
            repository("o/j", language=Language.TYPESCRIPT),
            repository("o/r", status=RepositoryStatus.RESERVE),
        ],
    )
    _write(backend, PULL_REQUEST_METRICS_SCHEMA, [pr_metrics(1, "o/p"), pr_metrics(1, "o/r")])
    _write(backend, RELEASE_METRICS_SCHEMA, [release_metrics_record(0, "o/j")])
    _write(
        backend,
        PULL_REQUESTS_SCHEMA,
        [pull_request_record(1, "o/p"), pull_request_record(1, "o/r")],
    )


def test_loads_the_records_and_the_language_of_the_starters(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path)
    _write_all(backend)

    data = AnalysisLoader(backend, _SUFFIX).load()

    assert data.language_of == {repo("o/p"): Language.PYTHON, repo("o/j"): Language.TYPESCRIPT}
    assert [record.repo_id for record in data.pr_metrics] == [repo("o/p")]
    assert [record.repo_id for record in data.release_metrics] == [repo("o/j")]
    assert [record.repo_id for record in data.pull_requests] == [repo("o/p")]
    assert data.pull_requests[0].reviewer_count == 1


@pytest.mark.parametrize(
    "schema",
    [REPOS_SCHEMA, PULL_REQUEST_METRICS_SCHEMA, RELEASE_METRICS_SCHEMA, PULL_REQUESTS_SCHEMA],
    ids=lambda schema: schema.name,
)
@pytest.mark.parametrize("empty", [False, True], ids=["missing", "empty"])
def test_a_missing_or_empty_input_asks_for_the_metrics_first(
    tmp_path: Path, schema: Schema[Any], empty: bool
) -> None:
    backend = CsvStorageBackend(tmp_path)
    _write_all(backend)
    if empty:
        _write(backend, schema, [])
    else:
        backend.path_for(schema, _SUFFIX).unlink()

    with pytest.raises(ContractViolation, match="run revarq-compute-metrics first"):
        AnalysisLoader(backend, _SUFFIX).load()
