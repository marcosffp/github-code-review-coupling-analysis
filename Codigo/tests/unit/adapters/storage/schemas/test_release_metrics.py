from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.repo_id import RepoId


def test_header_matches_data_contract() -> None:
    assert RELEASE_METRICS_SCHEMA.header == (
        "repo_id",
        "release_idx",
        "asi",
        "delta_i_release",
        "sar_medio_periodo",
    )
    assert RELEASE_METRICS_SCHEMA.key == ("repo_id", "release_idx")
    assert (RELEASE_METRICS_SCHEMA.name, RELEASE_METRICS_SCHEMA.folder) == (
        "metricas_release",
        "metricas",
    )


def test_round_trip() -> None:
    record = ReleaseMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(0),
        asi=0.42,
        delta_i_release=None,
        mean_sar_period=None,
    )

    row = RELEASE_METRICS_SCHEMA.encode(record)

    assert row["delta_i_release"] == ""
    assert row["sar_medio_periodo"] == ""
    assert RELEASE_METRICS_SCHEMA.decode(row) == record


def test_round_trip_with_all_values() -> None:
    record = ReleaseMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(3),
        asi=0.42,
        delta_i_release=0.05,
        mean_sar_period=0.3,
    )

    assert RELEASE_METRICS_SCHEMA.decode(RELEASE_METRICS_SCHEMA.encode(record)) == record
