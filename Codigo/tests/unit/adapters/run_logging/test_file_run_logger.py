from datetime import UTC, datetime
from pathlib import Path

from revarq.adapters.run_logging.file_run_logger import FileRunLogger
from tests.fakes.fake_clock import FakeClock


def test_appends_timestamped_lines(tmp_path: Path) -> None:
    path = tmp_path / "logs" / "collect-prs_P1.log"
    logger = FileRunLogger(path, FakeClock(datetime(2026, 1, 1, 12, tzinfo=UTC)))

    logger.info("sampled 20 PRs with seed 42")
    logger.failure("psf__requests", "HTTP 404")

    assert path.read_text(encoding="utf-8").splitlines() == [
        "2026-01-01T12:00:00Z INFO sampled 20 PRs with seed 42",
        "2026-01-01T12:00:00Z FAILURE psf__requests: HTTP 404",
    ]


def test_keeps_previous_lines(tmp_path: Path) -> None:
    path = tmp_path / "run.log"
    path.write_text("old\n", encoding="utf-8")

    FileRunLogger(path, FakeClock()).info("new")

    assert path.read_text(encoding="utf-8").splitlines()[0] == "old"


def test_message_with_newlines_stays_on_one_line(tmp_path: Path) -> None:
    path = tmp_path / "run.log"

    FileRunLogger(path, FakeClock()).failure("u", "line1\nline2\r")

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert lines[0].endswith("u: line1\\nline2\\r")
