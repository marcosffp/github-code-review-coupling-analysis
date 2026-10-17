from dataclasses import replace
from pathlib import Path
from typing import cast

from revarq.adapters.storage.schemas.candidates_decision import CANDIDATE_DECISION_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.ports.storage import RecordUpserter


def test_a_database_created_with_the_old_decision_key_is_migrated_in_place(
    tmp_path: Path,
) -> None:
    old_schema = replace(CANDIDATE_DECISION_SCHEMA, key=("repo_id",))
    record = FunnelDecisionRecord(
        RepoId("a", "b"), Language.PYTHON, 1, Decision.ELEGIVEL, Decision.ELEGIVEL,
        Decision.ELEGIVEL, Decision.ELEGIVEL, None,
    )  # fmt: skip
    backend = SqliteStorageBackend(tmp_path)
    backend.writer(old_schema, "P1").overwrite([record])
    backend.close()

    migrated = SqliteStorageBackend(tmp_path)
    reader = migrated.reader(CANDIDATE_DECISION_SCHEMA, "P1")
    assert reader.read_all() == [record]
    newer = replace(record, criterion_version="v9.9.9")
    writer = cast(
        RecordUpserter[FunnelDecisionRecord], migrated.writer(CANDIDATE_DECISION_SCHEMA, "P1")
    )
    writer.upsert([newer])
    assert len(reader.read_all()) == 2
