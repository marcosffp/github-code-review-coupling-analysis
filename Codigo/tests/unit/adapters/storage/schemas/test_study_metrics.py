from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.snapshot_edges import SNAPSHOT_COVERAGE_SCHEMA
from revarq.adapters.storage.schemas.study_metrics import (
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    RELIABILITY_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
)
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_coverage_record import SnapshotCoverageRecord
from revarq.domain.models.study_metrics_records import (
    ModulePairRecord,
    ModuleTotalRecord,
    PullRequestActivityRecord,
    ReliabilityRecord,
    RepositoryReviewRecord,
    RepositoryWindowRecord,
)

_REPO = RepoId.from_full_name("o/r")


def _repository(**changes: Any) -> RepositoryReviewRecord:
    values: dict[str, Any] = {
        "repo_id": _REPO,
        "language": Language.PYTHON,
        "human_prs": 4,
        "reviewed_prs": 3,
        "dr": 0.75,
        "ti_hours": 7.5,
        "ar": 1.5,
        "nr": 2,
    }
    return RepositoryReviewRecord(**{**values, **changes})


def _pull_request(**changes: Any) -> PullRequestActivityRecord:
    values: dict[str, Any] = {
        "repo_id": _REPO,
        "pr_id": 7,
        "language": Language.PYTHON,
        "window": 3,
        "production_files": 4,
        "comments_per_file": 1.25,
        "iteration_rate": 0.5,
        "coverage": 0.5,
        "reviewers": 2,
        "valid_reviews": 2,
        "rank_comments": 0.8,
        "rank_iterations": 0.4,
        "rank_coverage": 0.6,
        "rank_reviewers": 1.0,
        "sar": 0.7,
        "sar_equal": 0.7,
        "sar_residual": -0.125,
        "changed_lines": 30,
        "touched_module_count": 2,
    }
    return PullRequestActivityRecord(**{**values, **changes})


_ROWS: dict[str, Sequence[Any]] = {
    "metricas_repositorio": [
        _repository(),
        _repository(
            repo_id=RepoId.from_full_name("o/never"),
            human_prs=0,
            reviewed_prs=0,
            dr=None,
            ti_hours=None,
            ar=None,
            nr=0,
        ),
    ],
    "metricas_pr_v13": [_pull_request(), _pull_request(pr_id=8, window=None, sar_residual=None)],
    "metricas_repo_janela": [
        RepositoryWindowRecord(_REPO, Language.PYTHON, 1, 12, 11, 0.0125, True),
        RepositoryWindowRecord(_REPO, Language.PYTHON, 2, 3, 1, None, False),
    ],
    "metricas_confiabilidade_v13": [
        ReliabilityRecord("rq4", 40, 400, 0.31, 9.0, 0.8, "confirmatoria"),
        ReliabilityRecord("outro", 0, 0, None, None, None, None),
    ],
}
_SCHEMAS: tuple[Schema[Any], ...] = (
    REPOSITORY_REVIEW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    RELIABILITY_SCHEMA,
)


@pytest.mark.parametrize("schema", _SCHEMAS, ids=lambda schema: schema.name)
def test_the_rows_round_trip_with_the_empty_cells(schema: Schema[Any]) -> None:
    for record in _ROWS[schema.name]:
        assert schema.decode(schema.encode(record)) == record


@pytest.mark.parametrize("schema", _SCHEMAS, ids=lambda schema: schema.name)
@pytest.mark.parametrize("backend_name", ["csv", "sqlite"])
def test_the_rows_survive_either_storage_backend(
    schema: Schema[Any], backend_name: str, tmp_path: Path
) -> None:
    backend = (CsvStorageBackend if backend_name == "csv" else SqliteStorageBackend)(tmp_path)
    rows = list(_ROWS[schema.name])

    backend.writer(schema, "consolidado").overwrite(rows)

    stored = backend.reader(schema, "consolidado").read_all()
    assert sorted(map(repr, stored)) == sorted(map(repr, rows))


def test_header_names_and_keys_follow_the_document() -> None:
    assert REPOSITORY_REVIEW_SCHEMA.header == (
        "repo_id",
        "linguagem",
        "n_prs_humanos",
        "n_prs_revisados",
        "dr",
        "ti_horas",
        "ar",
        "nr",
        "linhas_producao",
        "idade_anos",
        "tem_ci",
        "n_autores_prs",
    )
    assert STUDY_PULL_REQUEST_SCHEMA.header[5:9] == ("c_pr", "i_pr", "a_pr", "n_pr")
    assert STUDY_PULL_REQUEST_SCHEMA.key == ("repo_id", "pr_id")
    assert REPOSITORY_WINDOW_SCHEMA.key == ("repo_id", "janela")
    assert RELIABILITY_SCHEMA.key == ("escopo",)


def test_module_pair_and_coverage_rows_round_trip() -> None:

    full = ModulePairRecord(
        _REPO, Language.PYTHON, "core", 3, 4, 0.5, 0.45, -0.0125, 12, 7, 9, 0.5, 0.75, None
    )
    na = ModulePairRecord(
        _REPO,
        Language.PYTHON,
        "core",
        14,
        0,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        "modulo_ausente",
    )
    for record in (full, na):
        assert MODULE_PAIR_SCHEMA.decode(MODULE_PAIR_SCHEMA.encode(record)) == record
    assert full.delta_i == pytest.approx(0.25)
    assert na.delta_i is None
    cover = SnapshotCoverageRecord(_REPO, 5, 100, 3)
    assert SNAPSHOT_COVERAGE_SCHEMA.decode(SNAPSHOT_COVERAGE_SCHEMA.encode(cover)) == cover
    assert cover.parsed_files == 97


def test_repository_characteristics_and_module_totals_round_trip() -> None:
    with_traits = _repository(production_loc=12_345, age_years=7.25, has_ci=False, contributors=31)
    bare = _repository()
    for traits in (with_traits, bare):
        encoded = REPOSITORY_REVIEW_SCHEMA.encode(traits)
        assert REPOSITORY_REVIEW_SCHEMA.decode(encoded) == traits
    assert REPOSITORY_REVIEW_SCHEMA.encode(bare)["tem_ci"] == ""
    assert REPOSITORY_REVIEW_SCHEMA.encode(with_traits)["tem_ci"] != ""
    total = ModuleTotalRecord(_REPO, Language.PYTHON, "core", 9, 0.4, 0.42, 0.5, 6, 11)
    empty = ModuleTotalRecord(_REPO, Language.PYTHON, "x", 0, None, None, None, None, None)
    assert MODULE_TOTAL_SCHEMA.decode(MODULE_TOTAL_SCHEMA.encode(total)) == total
    assert MODULE_TOTAL_SCHEMA.decode(MODULE_TOTAL_SCHEMA.encode(empty)) == empty
