from collections.abc import Mapping, Sequence
from pathlib import Path

from revarq.adapters.extractors.git_object_reader import GitObjectReader
from revarq.domain.errors import PermanentError
from revarq.ports.command_runner import CommandResult

_TIMEOUT = 5.0
_OID = "a" * 40


class _ScriptedBytesRunner:
    """Responde ao ``batch-check`` e ao ``cat-file --batch`` de um único blob."""

    def __init__(self) -> None:
        self.cat_file_calls: list[tuple[str, ...]] = []
        self.fetched = False

    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        stdin: bytes,
        env: Mapping[str, str] | None = None,
    ) -> bytes:
        if "--batch-check" in args:
            state = "blob 3" if self.fetched else "missing"
            return f"{_OID} {state}\n".encode()
        self.cat_file_calls.append(tuple(args))
        self.fetched = True
        return f"{_OID} blob 3\nabc\n".encode()


class _RefusingFetchRunner:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult:
        self.calls.append(tuple(args))
        raise PermanentError(f"git exited with 128: fatal: remote error: not our ref {_OID}")


def test_when_the_server_refuses_fetching_by_id_the_reader_falls_back_to_lazy_fetch() -> None:
    bytes_runner = _ScriptedBytesRunner()
    fetch_runner = _RefusingFetchRunner()
    reader = GitObjectReader(fetch_runner, bytes_runner, "git", _TIMEOUT)

    batch = reader.read_blobs(Path("/repo"), [_OID], max_bytes=100)

    assert batch.contents == {_OID: b"abc"}
    assert len(fetch_runner.calls) == 1
    assert "--no-lazy-fetch" not in bytes_runner.cat_file_calls[0]
    assert "--no-lazy-fetch" in bytes_runner.cat_file_calls[1]
