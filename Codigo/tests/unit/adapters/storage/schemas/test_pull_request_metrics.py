from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId


def test_header_matches_data_contract() -> None:
    assert PULL_REQUEST_METRICS_SCHEMA.header == (
        "repo_id",
        "pr_id",
        "dr",
        "ti",
        "ar",
        "sar",
        "delta_i",
        "delta_relativo",
        "linhas_alteradas",
        "modulos_prop",
        "tipo_pr",
    )
    assert PULL_REQUEST_METRICS_SCHEMA.key == ("repo_id", "pr_id")
    assert (PULL_REQUEST_METRICS_SCHEMA.name, PULL_REQUEST_METRICS_SCHEMA.folder) == (
        "metricas_pr",
        "metricas",
    )


def test_round_trip() -> None:
    record = PullRequestMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=7,
        review_density=1.25,
        iteration_rate=0.5,
        relative_coverage=0.5,
        review_activity_score=0.4125,
        changed_lines=80,
        modules_ratio=0.2,
        pr_type=PullRequestType.FEAT,
    )

    row = PULL_REQUEST_METRICS_SCHEMA.encode(record)

    assert row["sar"] == "0.4125"
    assert row["delta_i"] == ""
    assert PULL_REQUEST_METRICS_SCHEMA.decode(row) == record


def test_negative_delta_round_trip() -> None:
    record = PullRequestMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=8,
        review_density=1.0,
        iteration_rate=0.25,
        relative_coverage=0.5,
        review_activity_score=0.5,
        delta_i=-0.125,
        delta_relative=0.0625,
        changed_lines=10,
        modules_ratio=0.1,
        pr_type=PullRequestType.FIX,
    )

    row = PULL_REQUEST_METRICS_SCHEMA.encode(record)

    assert row["delta_i"] == "-0.1250"
    assert PULL_REQUEST_METRICS_SCHEMA.decode(row) == record
