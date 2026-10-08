from pathlib import Path

import pytest

from revarq.adapters.extractors.git_object_reader import GitObjectReader
from revarq.adapters.extractors.git_rename_resolver import GitRenameResolver, parse_name_status
from revarq.adapters.runner.subprocess_bytes_runner import SubprocessBytesRunner
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.domain.errors import PermanentError
from tests.fakes.git_repository import (
    commit_files,
    git,
    init_repository,
    make_partial_clone,
    needs_git,
)

_BODY = "".join(f"line {number} of the file\n" for number in range(40))


def _resolver() -> GitRenameResolver:
    runner = SubprocessRunner()
    reader = GitObjectReader(runner, SubprocessBytesRunner(), "git", 60)
    return GitRenameResolver(runner, reader, "git", 60)


def _move(repo: Path, old: str, new: str) -> None:
    (repo / new).parent.mkdir(parents=True, exist_ok=True)
    git(repo, "mv", old, new)


def test_the_parser_keeps_renames_and_copies_and_ignores_other_statuses() -> None:
    output = "R087\0old.py\0new.py\0C075\0orig.py\0copy.py\0M\0same.py\0A\0added.py\0D\0gone.py\0"

    assert parse_name_status(output) == {"new.py": "old.py", "copy.py": "orig.py"}


def test_the_parser_accepts_empty_output() -> None:
    assert parse_name_status("") == {}


@needs_git
def test_a_pure_rename_maps_the_new_path_to_the_old_one(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"old.py": _BODY, "keep.py": "k\n"})
    _move(repo, "old.py", "new.py")
    merge = commit_files(repo, {})

    assert _resolver().renames(repo, parent, merge) == {"new.py": "old.py"}


@needs_git
def test_a_rename_with_content_changes_is_still_a_rename(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"old.py": _BODY})
    _move(repo, "old.py", "d/new.py")
    merge = commit_files(repo, {"d/new.py": _BODY.replace("line 3 ", "changed ")})

    assert _resolver().renames(repo, parent, merge) == {"d/new.py": "old.py"}


@needs_git
def test_several_renames_in_one_pull_request(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(
        repo,
        {"a.py": _BODY + "a\n", "b.py": _BODY.upper(), "c.py": "unrelated\n" * 30, "m.py": "m\n"},
    )
    _move(repo, "a.py", "x/a2.py")
    _move(repo, "b.py", "x/b2.py")
    merge = commit_files(repo, {"m.py": "m changed\n"})

    assert _resolver().renames(repo, parent, merge) == {"x/a2.py": "a.py", "x/b2.py": "b.py"}


@needs_git
def test_a_copy_is_not_reported_without_copy_detection(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"orig.py": _BODY})
    merge = commit_files(repo, {"copy.py": _BODY})

    assert _resolver().renames(repo, parent, merge) == {}


@needs_git
def test_a_delete_plus_unrelated_add_is_not_a_rename(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"gone.py": _BODY})
    merge = commit_files(repo, {"gone.py": None, "other.py": "completely different\n" * 30})

    assert _resolver().renames(repo, parent, merge) == {}


@needs_git
def test_paths_with_unusual_characters_are_returned_verbatim(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"café.py": _BODY})
    _move(repo, "café.py", "dir/ação.py")
    merge = commit_files(repo, {})

    assert _resolver().renames(repo, parent, merge) == {"dir/ação.py": "café.py"}


@needs_git
def test_commits_missing_from_a_partial_clone_are_fetched_first(tmp_path: Path) -> None:
    origin = init_repository(tmp_path / "origin")
    parent = commit_files(origin, {"old.py": _BODY})
    git(origin, "mv", "old.py", "new.py")
    merge = commit_files(origin, {"new.py": _BODY + "tail\n"})
    clone = make_partial_clone(origin, tmp_path / "clone")

    assert _resolver().renames(clone, parent, merge) == {"new.py": "old.py"}


@needs_git
def test_an_unknown_commit_is_a_permanent_error(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    known = commit_files(repo, {"a.py": ""})

    with pytest.raises(PermanentError):
        _resolver().renames(repo, known, "f" * 40)
