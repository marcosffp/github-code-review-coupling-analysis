from revarq.domain.models.progress_status import ProgressStatus


def test_status_values() -> None:
    assert [status.value for status in ProgressStatus] == ["ok", "falha"]
