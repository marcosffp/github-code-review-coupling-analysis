import json
from datetime import UTC, datetime

from revarq.application.funnel_v13 import evidence_codec as codec
from revarq.application.funnel_v13.evidence import PairInputs, StructuralMeasures
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata


def _metadata(**overrides: object) -> RepositoryMetadata:
    values: dict[str, object] = {
        "repo_id": RepoId("acme", "widgets"),
        "primary_language": "Python",
        "stars": 10,
        "merged_pr_total": 50,
        "last_commit_at": datetime(2026, 9, 1, tzinfo=UTC),
        "default_branch": "main",
    }
    return RepositoryMetadata(**(values | overrides))  # type: ignore[arg-type]


def test_continuous_integration_presence_survives_the_ledger() -> None:
    for has_ci in (True, False, None):
        saved = codec.encode_metadata(_metadata(has_ci=has_ci))

        assert codec.decode_metadata(saved).has_ci is has_ci


def test_metadata_saved_before_the_ci_column_existed_still_loads() -> None:
    old = json.loads(codec.encode_metadata(_metadata()))
    del old["has_ci"]

    assert codec.decode_metadata(json.dumps(old)).has_ci is None


def test_production_loc_survives_the_ledger() -> None:
    measures = StructuralMeasures(10, 10, 40, 100, 98, 200, 20, None, production_loc=12_345)

    assert codec.decode_structure(codec.encode_structure(measures)).production_loc == 12_345


def test_structure_saved_before_the_loc_column_existed_still_loads() -> None:
    old = json.loads(codec.encode_structure(StructuralMeasures(10, 10, 40, 100, 98, 200, 20, 6)))
    del old["production_loc"]

    assert codec.decode_structure(json.dumps(old)).production_loc is None


def test_the_pair_inputs_survive_the_ledger() -> None:
    pairs = PairInputs((0, 12, 3, *([0] * 10)), (None, 5, 6, *range(7, 18)))
    measures = StructuralMeasures(10, 10, 40, 100, 98, 200, 20, 4, pairs=pairs)

    loaded = codec.decode_structure(codec.encode_structure(measures))

    assert loaded.pairs == pairs
    assert loaded.valid_pairs == 4


def test_a_pair_failure_survives_the_ledger_and_old_rows_have_no_pairs() -> None:
    failed = StructuralMeasures(10, 10, 40, 100, 98, 200, 20, None, pair_failure="boom")
    old = json.loads(codec.encode_structure(failed))
    del old["pairs"], old["pair_failure"]

    assert codec.decode_structure(codec.encode_structure(failed)).pair_failure == "boom"
    loaded = codec.decode_structure(json.dumps(old))
    assert (loaded.pairs, loaded.pair_failure) == (None, None)
