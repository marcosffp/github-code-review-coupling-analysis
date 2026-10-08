import json
from collections.abc import Callable
from pathlib import Path

import pytest

from revarq.adapters.extractors.git_object_reader import GitObjectReader, parse_batch_output
from revarq.adapters.runner.subprocess_bytes_runner import SubprocessBytesRunner
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.adapters.vcs.git.network_gate import NetworkGate
from revarq.domain.errors import PermanentError
from tests.fakes.fake_clock import FakeClock, FakeSleeper
from tests.fakes.git_repository import (
    commit_files,
    git,
    init_repository,
    make_partial_clone,
    needs_git,
)

_TIMEOUT = 60.0


class _CountingGate(NetworkGate):
    def __init__(self) -> None:
        super().__init__(FakeSleeper(FakeClock()), concurrency=1, max_attempts=1)
        self.runs = 0

    def run[T](self, operation: Callable[[], T]) -> T:
        self.runs += 1
        return super().run(operation)


def _reader(network: NetworkGate | None = None) -> GitObjectReader:
    return GitObjectReader(
        SubprocessRunner(), SubprocessBytesRunner(), "git", _TIMEOUT, network=network
    )


def _upload_pack_runs(trace: Path) -> int:
    events = [json.loads(line) for line in trace.read_text().splitlines() if line.strip()]
    return sum(1 for event in events if event.get("name") == "upload-pack")


# --- parser -----------------------------------------------------------------


def test_parse_batch_output_reads_sizes_in_bytes_and_missing_objects() -> None:
    first = "caf\xe9".encode()
    output = b"a" * 40 + b" blob 5\n" + first + b"\n" + b"b" * 40 + b" missing\n"
    output += b"c" * 40 + b" blob 0\n\n"

    assert parse_batch_output(output) == {"a" * 40: first, "b" * 40: None, "c" * 40: b""}


def test_parse_batch_output_rejects_a_truncated_stream() -> None:
    with pytest.raises(PermanentError, match="truncated"):
        parse_batch_output(b"a" * 40 + b" blob 10\nshort")


def test_parse_batch_output_rejects_a_malformed_header() -> None:
    with pytest.raises(PermanentError, match="malformed"):
        parse_batch_output(b"nonsense\n")


# --- repositório local completo --------------------------------------------


@needs_git
def test_tree_maps_paths_to_blob_ids_and_skips_submodules(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "repo")
    sha = commit_files(repo, {"a/b.py": "x = 1\n", "c.ts": "export {}\n"})
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{sha},sub")
    git(repo, "commit", "-q", "-m", "submodule")

    tree = _reader().tree(repo, "HEAD")

    assert set(tree) == {"a/b.py", "c.ts"}
    assert tree["c.ts"] == git(repo, "rev-parse", "HEAD:c.ts")


@needs_git
def test_read_blobs_returns_bytes_and_skips_large_ones(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "repo")
    commit_files(repo, {"small.py": "x = 1\n", "big.py": "y" * 100, "bin.dat": b"\x00\xff\x01"})
    oids = {
        name: git(repo, "rev-parse", f"HEAD:{name}") for name in ("small.py", "big.py", "bin.dat")
    }

    batch = _reader().read_blobs(repo, list(oids.values()), max_bytes=50)

    assert batch.contents[oids["small.py"]] == b"x = 1\n"
    assert batch.contents[oids["bin.dat"]] == b"\x00\xff\x01"
    assert oids["big.py"] not in batch.contents
    assert "larger than 50 bytes" in batch.skipped[oids["big.py"]]


@needs_git
def test_read_blobs_reports_unknown_objects_as_skipped(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "repo")
    commit_files(repo, {"a.py": "x\n"})

    batch = _reader().read_blobs(repo, ["0" * 40], max_bytes=50)

    assert batch.contents == {}
    assert batch.skipped == {"0" * 40: "blob not found in the repository"}


@needs_git
def test_read_blobs_with_no_ids_runs_no_process(tmp_path: Path) -> None:
    batch = _reader().read_blobs(tmp_path / "does-not-exist", [], max_bytes=10)

    assert batch.contents == {}
    assert batch.skipped == {}


# --- clone parcial ----------------------------------------------------------


def _partial_fixture(tmp_path: Path, files: int = 12) -> tuple[Path, Path, str]:
    origin = init_repository(tmp_path / "origin")
    commit_files(origin, {f"src/m{i}.ts": f"export const v{i} = {i};\n" for i in range(files)})
    clone = make_partial_clone(origin, tmp_path / "clone")
    sha = git(origin, "rev-parse", "HEAD")
    return origin, clone, sha


@needs_git
def test_missing_blobs_are_fetched_in_one_round_trip_not_one_per_blob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, clone, sha = _partial_fixture(tmp_path)
    reader = _reader()
    tree = reader.tree(clone, sha)
    trace = tmp_path / "trace.json"
    monkeypatch.setenv("GIT_TRACE2_EVENT", str(trace))

    batch = reader.read_blobs(clone, list(tree.values()), max_bytes=1000)

    assert len(batch.contents) == 12
    assert batch.contents[tree["src/m3.ts"]] == b"export const v3 = 3;\n"
    assert _upload_pack_runs(trace) == 1


@needs_git
def test_the_lazy_fetch_baseline_costs_one_round_trip_per_blob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Documenta a medida: ``cat-file --batch`` sem pré-busca busca um blob por vez."""
    _, clone, sha = _partial_fixture(tmp_path)
    oids = git(clone, "ls-tree", "-r", sha).splitlines()
    ids = "\n".join(line.split()[2] for line in oids) + "\n"
    trace = tmp_path / "trace.json"
    monkeypatch.setenv("GIT_TRACE2_EVENT", str(trace))

    SubprocessBytesRunner().run(["git", "cat-file", "--batch"], clone, _TIMEOUT, ids.encode())

    assert _upload_pack_runs(trace) == 12


@needs_git
def test_network_operations_go_through_the_gate(tmp_path: Path) -> None:
    origin, clone, _ = _partial_fixture(tmp_path)
    new_sha = commit_files(origin, {"src/new.ts": "export {}\n"})
    gate = _CountingGate()
    reader = _reader(gate)

    reader.ensure_commits(clone, [new_sha])
    tree = reader.tree(clone, new_sha)
    reader.read_blobs(clone, list(tree.values()), max_bytes=1000)

    assert gate.runs == 2  # um fetch do commit e um fetch dos blobs


@needs_git
def test_ensure_commits_fetches_only_the_missing_commits(tmp_path: Path) -> None:
    origin, clone, old_sha = _partial_fixture(tmp_path)
    new_sha = commit_files(origin, {"src/new.ts": "export {}\n"})
    gate = _CountingGate()

    _reader(gate).ensure_commits(clone, [old_sha, new_sha])
    _reader(gate).ensure_commits(clone, [old_sha, new_sha])

    assert gate.runs == 1
    assert git(clone, "cat-file", "-t", new_sha) == "commit"


@needs_git
def test_nothing_is_fetched_when_everything_is_local(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "repo")
    sha = commit_files(repo, {"a.ts": "export {}\n"})
    gate = _CountingGate()
    reader = _reader(gate)

    reader.ensure_commits(repo, [sha])
    reader.read_blobs(repo, list(reader.tree(repo, sha).values()), max_bytes=100)

    assert gate.runs == 0


@needs_git
def test_the_reader_ignores_the_users_git_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Um ``insteadOf`` global não pode desviar o fetch: o ambiente do git ignora o gitconfig."""
    origin, clone, _ = _partial_fixture(tmp_path)
    new_sha = commit_files(origin, {"src/new.ts": "export {}\n"})
    hostile = tmp_path / "gitconfig"
    hostile.write_text(f'[url "{tmp_path}/nowhere/"]\n\tinsteadOf = {origin.as_uri()}\n')
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(hostile))

    _reader().ensure_commits(clone, [new_sha])

    assert git(clone, "cat-file", "-t", new_sha) == "commit"
