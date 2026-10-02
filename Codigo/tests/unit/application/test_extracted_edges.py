from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.extracted_edges import ExtractedEdges
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from tests.fakes.contract_builders import edge, repo, sha
from tests.fakes.fake_clock import FakeClock
from tests.fakes.in_memory_records import InMemoryRecords

_STAGE = "extract-edges"


def _progress() -> RecordProgressStore:
    records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
    return RecordProgressStore(records, records, FakeClock())


def _mark(progress: RecordProgressStore, commit: str, status: ProgressStatus) -> None:
    progress.mark(_STAGE, f"{repo()}@{sha(commit)}", status)


def test_a_completed_commit_returns_its_rows() -> None:
    progress = _progress()
    _mark(progress, "a", ProgressStatus.OK)
    rows: list[EdgeRecord] = [edge(commit_sha=sha("a")), edge(commit_sha=sha("b"))]

    result = ExtractedEdges(progress, rows).at(repo(), sha("a"))

    assert result == (rows[0],)


def test_a_completed_commit_without_edges_returns_an_empty_tuple() -> None:
    progress = _progress()
    _mark(progress, "a", ProgressStatus.OK)

    assert ExtractedEdges(progress, []).at(repo(), sha("a")) == ()


def test_a_commit_never_extracted_returns_none() -> None:
    rows = [edge(commit_sha=sha("a"))]

    assert ExtractedEdges(_progress(), rows).at(repo(), sha("a")) is None


def test_a_failed_extraction_returns_none() -> None:
    progress = _progress()
    _mark(progress, "a", ProgressStatus.FAILURE)

    assert ExtractedEdges(progress, []).at(repo(), sha("a")) is None


def test_extractor_of_uses_any_row_of_the_repository() -> None:
    rows = [
        edge(commit_sha=sha("b"), extractor="tool-2"),
        edge(commit_sha=sha("a"), extractor="tool-1"),
        edge("o/other", extractor="tool-0"),
    ]

    assert ExtractedEdges(_progress(), rows).extractor_of(repo()) == "tool-1"


def test_extractor_of_is_none_without_rows_for_the_repository() -> None:
    assert ExtractedEdges(_progress(), [edge("o/other")]).extractor_of(repo()) is None
