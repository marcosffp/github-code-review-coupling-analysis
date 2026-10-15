from revarq.adapters.storage.schemas.candidate_measures import CANDIDATE_MEASURES_SCHEMA
from revarq.domain.models.measures_record import MeasuresRecord
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_funnel_evidence import passing_commits, passing_measures

_REPO = RepoId("psf", "requests")


def test_a_fully_measured_record_round_trips() -> None:
    record = MeasuresRecord.of(_REPO, "k", 2000, passing_measures(), passing_commits())

    row = CANDIDATE_MEASURES_SCHEMA.encode(record)

    assert row["chave_validade"] == "k"
    assert CANDIDATE_MEASURES_SCHEMA.decode(row) == record
    assert record.pr_measures() == passing_measures()
    assert record.commit_counts() == passing_commits()


def test_a_partial_record_keeps_the_unmeasured_parts_empty() -> None:
    record = MeasuresRecord.of(_REPO, "k", 50, None, None)

    row = CANDIDATE_MEASURES_SCHEMA.encode(record)

    assert row["n_prs_medidos"] == ""
    assert row["n_commits"] == ""
    assert CANDIDATE_MEASURES_SCHEMA.decode(row) == record
    assert record.pr_measures() is None
    assert record.commit_counts() is None


def test_merging_adds_what_the_fresh_evaluation_measured() -> None:
    cached = MeasuresRecord.of(_REPO, "k", 2000, passing_measures(), None)
    fresh = MeasuresRecord.of(_REPO, "k", None, None, passing_commits())

    merged = cached.merged_with(fresh)

    assert merged == MeasuresRecord.of(_REPO, "k", 2000, passing_measures(), passing_commits())
