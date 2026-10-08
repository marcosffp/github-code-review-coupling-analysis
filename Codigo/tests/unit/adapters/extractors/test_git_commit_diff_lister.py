from pathlib import Path

import pytest

from revarq.adapters.extractors.git_commit_diff_lister import GitCommitDiffLister
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.domain.errors import PermanentError
from tests.fakes.git_repository import commit_files, git, init_repository, needs_git

pytestmark = needs_git


def _lister() -> GitCommitDiffLister:
    return GitCommitDiffLister(SubprocessRunner(), "git", 60)


def test_lists_added_modified_and_removed_files(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"a.py": "x\n", "b.py": "y\n", "keep.py": "k\n"})
    merge = commit_files(repo, {"a.py": "x2\n", "b.py": None, "d/c.py": "new\n"})

    assert _lister().changed_paths(repo, parent, merge) == {"a.py", "b.py", "d/c.py"}


def test_a_rename_lists_the_old_and_the_new_path(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"old.py": "same content\n" * 10})
    git(repo, "mv", "old.py", "new.py")
    merge = commit_files(repo, {})

    assert _lister().changed_paths(repo, parent, merge) == {"old.py", "new.py"}


def test_identical_commits_have_no_changed_files(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"a.py": ""})
    merge = commit_files(repo, {})

    assert _lister().changed_paths(repo, parent, merge) == set()


def test_paths_with_unusual_characters_are_returned_verbatim(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    parent = commit_files(repo, {"a.py": ""})
    merge = commit_files(repo, {"dir/ação café.py": "x\n"})

    assert _lister().changed_paths(repo, parent, merge) == {"dir/ação café.py"}


def test_an_unknown_commit_is_a_permanent_error(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    known = commit_files(repo, {"a.py": ""})

    with pytest.raises(PermanentError):
        _lister().changed_paths(repo, known, "f" * 40)
