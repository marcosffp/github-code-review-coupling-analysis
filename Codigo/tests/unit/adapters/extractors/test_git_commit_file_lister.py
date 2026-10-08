from pathlib import Path

import pytest

from revarq.adapters.extractors.git_commit_file_lister import GitCommitFileLister
from revarq.adapters.extractors.git_object_reader import GitObjectReader
from revarq.adapters.runner.subprocess_bytes_runner import SubprocessBytesRunner
from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.domain.errors import PermanentError
from tests.fakes.git_repository import commit_files, init_repository, needs_git

pytestmark = needs_git


def _lister() -> GitCommitFileLister:
    return GitCommitFileLister(
        GitObjectReader(SubprocessRunner(), SubprocessBytesRunner(), "git", 60)
    )


def test_lists_the_files_of_each_commit(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    first = commit_files(repo, {"a.py": "", "d/b.py": ""})
    second = commit_files(repo, {"a.py": None, "c.py": ""})

    assert sorted(_lister().files(repo, first)) == ["a.py", "d/b.py"]
    assert sorted(_lister().files(repo, second)) == ["c.py", "d/b.py"]


def test_an_unknown_commit_is_a_permanent_error(tmp_path: Path) -> None:
    repo = init_repository(tmp_path / "r")
    commit_files(repo, {"a.py": ""})

    with pytest.raises(PermanentError):
        _lister().files(repo, "f" * 40)
