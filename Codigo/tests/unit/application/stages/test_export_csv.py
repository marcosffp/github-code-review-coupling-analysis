import pytest

from revarq.application.stages.export_csv import ExportCsv
from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.ports.csv_export import ExportFile
from tests.fakes.fake_run_logger import FakeRunLogger


class _Recorder:
    def __init__(self) -> None:
        self.written: list[str] = []

    def file(self, schema: str, suffix: str, rows: int | None = 1) -> ExportFile:
        name = f"{schema}_{suffix}"

        def write() -> int | None:
            self.written.append(name)
            return rows

        return ExportFile(name, schema, write)


def _failing(schema: str, suffix: str, error: Exception) -> ExportFile:
    def write() -> int | None:
        raise error

    return ExportFile(f"{schema}_{suffix}", schema, write)


def test_every_file_is_written_in_order() -> None:
    recorder = _Recorder()
    files = [recorder.file("repos", "P1"), recorder.file("reviews", "P1")]

    summary = ExportCsv(files, FakeRunLogger(), None).run(frozenset())

    assert recorder.written == ["repos_P1", "reviews_P1"]
    assert summary.completed == ("repos_P1", "reviews_P1")
    assert not summary.has_failures


def test_only_keeps_the_files_of_the_chosen_schemas() -> None:
    recorder = _Recorder()
    files = [
        recorder.file("repos", "P1"),
        recorder.file("reviews", "P1"),
        recorder.file("reviews", "consolidado"),
    ]

    summary = ExportCsv(files, FakeRunLogger(), None).run(frozenset({"reviews"}))

    assert recorder.written == ["reviews_P1", "reviews_consolidado"]
    assert summary.skipped == ()


def test_an_unknown_schema_name_is_a_configuration_error_listing_the_known_ones() -> None:
    recorder = _Recorder()
    stage = ExportCsv(
        [recorder.file("repos", "P1"), recorder.file("reviews", "P1")], FakeRunLogger(), None
    )

    with pytest.raises(ConfigurationError, match=r"unknown schema 'nope'.*repos, reviews"):
        stage.run(frozenset({"nope"}))

    assert recorder.written == []


def test_a_file_with_nothing_to_export_is_skipped() -> None:
    recorder = _Recorder()
    files = [recorder.file("repos", "P1"), recorder.file("repos", "P2", rows=None)]

    summary = ExportCsv(files, FakeRunLogger(), None).run(frozenset())

    assert summary.completed == ("repos_P1",)
    assert summary.skipped == ("repos_P2",)


def test_a_failing_file_is_reported_and_the_others_still_run() -> None:
    recorder = _Recorder()
    logger = FakeRunLogger()
    files = [
        _failing("repos", "P1", ContractViolation("repos_P1.csv: unexpected header")),
        recorder.file("reviews", "P1"),
    ]

    summary = ExportCsv(files, logger, None).run(frozenset())

    assert summary.completed == ("reviews_P1",)
    assert summary.failed == ("repos_P1: repos_P1.csv: unexpected header",)
    assert logger.failures == [("repos_P1", "repos_P1.csv: unexpected header")]


def test_an_unexpected_error_aborts_the_stage() -> None:
    files = [_failing("repos", "P1", RuntimeError("bug"))]

    with pytest.raises(RuntimeError, match="bug"):
        ExportCsv(files, FakeRunLogger(), None).run(frozenset())


def test_the_notice_is_kept_for_the_command() -> None:
    assert ExportCsv([], FakeRunLogger(), "already csv").notice == "already csv"
    assert ExportCsv([], FakeRunLogger(), None).notice is None
