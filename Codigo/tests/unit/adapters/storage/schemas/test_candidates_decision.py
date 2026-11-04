from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from revarq.adapters.storage.schemas.candidates_decision import (
    CANDIDATE_DECISION_SCHEMA,
    CANDIDATE_EVALUATION_SCHEMA,
    RAW_EVIDENCE_SCHEMA,
)
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.funnel.records import (
    CriterionEvaluationRecord,
    FunnelDecisionRecord,
    RawEvidenceRecord,
)
from revarq.domain.funnel.states import CriterionState, Decision, Rq
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.ports.storage import RecordUpserter

_REPO = RepoId("psf", "requests")


def test_decision_round_trip_with_and_without_a_failed_criterion() -> None:
    approved = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 3, Decision.ELEGIVEL, Decision.ELEGIVEL,
        Decision.NAO_ELEGIVEL, Decision.INDETERMINADO, None,
    )  # fmt: skip
    rejected = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 4, Decision.NAO_ELEGIVEL, Decision.NAO_ELEGIVEL,
        Decision.NAO_ELEGIVEL, Decision.NAO_ELEGIVEL, "T6", 2,
    )  # fmt: skip
    for record in (approved, rejected):
        assert CANDIDATE_DECISION_SCHEMA.decode(CANDIDATE_DECISION_SCHEMA.encode(record)) == record
    assert CANDIDATE_DECISION_SCHEMA.key == ("repo_id", "versao_criterio")


def test_evaluation_round_trip_and_composite_key() -> None:
    record = CriterionEvaluationRecord(
        _REPO, Rq.RQ3, "S1", CriterionState.REPROVA, "modules=2 < 3", "2", ">= 3"
    )
    row = CANDIDATE_EVALUATION_SCHEMA.encode(record)

    assert CANDIDATE_EVALUATION_SCHEMA.decode(row) == record
    assert CANDIDATE_EVALUATION_SCHEMA.key == ("repo_id", "rq", "criterio", "versao_criterio")


def test_persistent_failure_needs_two_attempts() -> None:
    once = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 1, Decision.NAO_DETERMINADO, Decision.NAO_DETERMINADO,
        Decision.NAO_DETERMINADO, Decision.NAO_DETERMINADO, None,
    )  # fmt: skip
    assert once.retryable
    assert not once.resolved
    twice = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 1, Decision.NAO_DETERMINADO, Decision.NAO_DETERMINADO,
        Decision.NAO_DETERMINADO, Decision.NAO_DETERMINADO, None, 2,
    )  # fmt: skip
    assert twice.persistent_failure
    assert twice.resolved
    assert not twice.retryable


def test_raw_evidence_round_trip_and_key_without_a_criterion_version() -> None:
    record = RawEvidenceRecord(
        _REPO, "merged_pr_count", "2023-07-01..2026-10-24", "abc", "v1",
        datetime(2026, 10, 24, tzinfo=UTC), '{"merged_prs":42}',
    )  # fmt: skip

    assert RAW_EVIDENCE_SCHEMA.decode(RAW_EVIDENCE_SCHEMA.encode(record)) == record
    assert RAW_EVIDENCE_SCHEMA.key == ("repo_id", "recurso", "escopo", "hash_requisicao", "formato")
    assert "versao_criterio" not in RAW_EVIDENCE_SCHEMA.header


def test_a_new_criterion_version_adds_a_row_and_keeps_the_old_one(tmp_path: Path) -> None:
    first = FunnelDecisionRecord(
        _REPO, Language.PYTHON, 1, Decision.ELEGIVEL, Decision.ELEGIVEL,
        Decision.ELEGIVEL, Decision.ELEGIVEL, None,
    )  # fmt: skip
    second = replace(first, criterion_version="v9.9.9", rq1=Decision.NAO_ELEGIVEL)
    writer = cast(
        RecordUpserter[FunnelDecisionRecord],
        SqliteStorageBackend(tmp_path).writer(CANDIDATE_DECISION_SCHEMA, "P1"),
    )

    writer.upsert([first])
    writer.upsert([second])

    stored = SqliteStorageBackend(tmp_path).reader(CANDIDATE_DECISION_SCHEMA, "P1").read_all()
    assert {r.criterion_version for r in stored} == {first.criterion_version, "v9.9.9"}
