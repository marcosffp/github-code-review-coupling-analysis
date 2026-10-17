"""``compute-study-metrics`` de ponta a ponta: composição, ambos os adaptadores e determinismo."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.candidates_decision import (
    CANDIDATE_DECISION_SCHEMA,
    RAW_EVIDENCE_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.study_metrics import (
    RELIABILITY_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
)
from revarq.application.funnel_v13 import evidence_codec as codec
from revarq.application.funnel_v13.evidence import STUDY_END, PairInputs, StructuralMeasures
from revarq.application.funnel_v13.ledger import request_hash
from revarq.cli.compute_study_metrics import main as compute_study_metrics
from revarq.domain.funnel.records import FunnelDecisionRecord, RawEvidenceRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.review_state import ReviewState
from revarq.factories.container import CONSOLIDATED_SUFFIX
from revarq.factories.storage_factory import StorageFactory
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import pull_request_record, repo, repository
from tests.fakes.detail_builders import commit_row, file_row, inline_row, review_row

_START = datetime(2023, 8, 1, tzinfo=UTC)  # janela 1
_NAME = "o/r"


def _decision() -> FunnelDecisionRecord:
    return FunnelDecisionRecord(
        repo_id=repo(_NAME),
        language=Language.PYTHON,
        position=1,
        rq1=Decision.ELEGIVEL,
        rq2=Decision.ELEGIVEL,
        rq3=Decision.ELEGIVEL,
        rq4=Decision.ELEGIVEL,
        failed_criterion=None,
    )


def _structure_row() -> RawEvidenceRecord:
    scope = STUDY_END.date().isoformat()
    pairs = PairInputs((12, 12, *([0] * 11)), (4, 10, 15, 15, *([None] * 10)))
    measures = StructuralMeasures(5, 5, 25, 100, 100, 50, 0, 2, pairs=pairs)
    return RawEvidenceRecord(
        repo(_NAME),
        "structure",
        scope,
        request_hash("structure", scope),
        codec.FORMAT,
        datetime(2026, 10, 24, tzinfo=UTC),
        codec.encode_structure(measures),
    )


def _populate(backend: StorageBackend, member: Member) -> None:
    def write(schema: Schema[Any], records: list[Any]) -> None:
        backend.writer(schema, CONSOLIDATED_SUFFIX).overwrite(records)

    prs, reviews, inline, commits, files = [], [], [], [], []
    for pr_id in range(1, 25):  # 12 PRs na janela 1 e 12 na janela 2
        created = _START + timedelta(days=(pr_id - 1) // 12 * 100, hours=pr_id)
        prs.append(
            pull_request_record(
                pr_id,
                _NAME,
                created_at=created,
                merged_at=created + timedelta(hours=30),
                touched_modules=(),
                touched_module_count=0,
                changed_lines=10 * pr_id,
            )
        )
        files += [file_row(pr_id, f"src/m{n}.py", _NAME) for n in (1, 2)]
        reviews.append(
            review_row(
                pr_id,
                f"r{pr_id}",
                author_login="bob" if pr_id % 2 else "carol",
                state=ReviewState.APPROVED,
                body="",
                submitted_at=created + timedelta(hours=2),
            )
        )
        commits.append(commit_row(pr_id, "c", 1, _NAME, committed_at=created + timedelta(hours=3)))
        if pr_id % 3 == 0:
            inline.append(
                inline_row(
                    pr_id,
                    f"i{pr_id}",
                    _NAME,
                    review_id=f"r{pr_id}",
                    path="src/m1.py",
                    created_at=created + timedelta(hours=4),
                )
            )
    write(REPOS_SCHEMA, [repository(_NAME)])
    write(PULL_REQUESTS_SCHEMA, prs)
    write(PULL_REQUEST_FILES_SCHEMA, files)
    write(REVIEWS_SCHEMA, reviews)
    write(INLINE_COMMENTS_SCHEMA, inline)
    write(CONVERSATION_COMMENTS_SCHEMA, [])
    write(PULL_REQUEST_COMMITS_SCHEMA, commits)
    backend.writer(CANDIDATE_DECISION_SCHEMA, member.value).overwrite([_decision()])
    backend.writer(RAW_EVIDENCE_SCHEMA, member.value).overwrite([_structure_row()])


def _run(directory: Path, adapter: str) -> tuple[StorageBackend, int]:
    directory.mkdir()
    config = build_app_config(directory, adapter=adapter, window_end="2026-10-23")
    backend = StorageFactory().create(config.storage.adapter, config.run.data_dir)
    _populate(backend, config.run.member)
    return backend, compute_study_metrics(["--config", str(directory / "revarq.toml")])


def _cells(backend: StorageBackend, schema: Schema[Any]) -> list[tuple[str, ...]]:
    records = backend.reader(schema, CONSOLIDATED_SUFFIX).read_all()
    return [tuple(schema.encode(record).values()) for record in records]


@pytest.mark.parametrize("adapter", ["csv", "sqlite"])
def test_the_four_tables_are_written_from_the_stored_pull_requests(
    adapter: str, tmp_path: Path
) -> None:
    backend, code = _run(tmp_path / adapter, adapter)

    assert code == 0
    (repository_row,) = backend.reader(REPOSITORY_REVIEW_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert (repository_row.human_prs, repository_row.reviewed_prs) == (24, 24)
    assert repository_row.dr == 1.0
    assert repository_row.nr == 2
    assert repository_row.ar == 1.0  # um review válido por PR
    assert repository_row.ti_hours == 2.0
    pull_requests = backend.reader(STUDY_PULL_REQUEST_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert len(pull_requests) == 24
    assert all(0.0 <= row.sar <= 1.0 for row in pull_requests)
    assert all(row.sar_residual is not None for row in pull_requests)
    # os PRs com comentário inline cobrem 1 dos 2 arquivos de produção
    assert {row.coverage for row in pull_requests} == {0.0, 0.5}
    windows = {
        w.window: w
        for w in backend.reader(REPOSITORY_WINDOW_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    }
    assert (windows[1].prs, windows[1].reviewed_prs) == (12, 12)
    assert windows[1].exposure is not None
    assert (windows[1].edges, windows[2].edges) == (10, 15)
    assert windows[1].growth == pytest.approx(0.5)
    assert windows[2].growth == pytest.approx(0.0)
    assert windows[1].valid_pair
    (reliability,) = backend.reader(RELIABILITY_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert reliability.scope == "rq4"


def test_both_adapters_write_the_same_cells_and_a_second_run_changes_nothing(
    tmp_path: Path,
) -> None:
    csv, _ = _run(tmp_path / "csv", "csv")
    sqlite, _ = _run(tmp_path / "sqlite", "sqlite")
    schemas = (
        REPOSITORY_REVIEW_SCHEMA,
        STUDY_PULL_REQUEST_SCHEMA,
        REPOSITORY_WINDOW_SCHEMA,
        RELIABILITY_SCHEMA,
    )
    before = {schema.name: _cells(csv, schema) for schema in schemas}

    again = compute_study_metrics(["--config", str(tmp_path / "csv" / "revarq.toml")])

    assert again == 0
    for schema in schemas:
        assert _cells(csv, schema) == _cells(sqlite, schema) == before[schema.name]
        assert before[schema.name]
