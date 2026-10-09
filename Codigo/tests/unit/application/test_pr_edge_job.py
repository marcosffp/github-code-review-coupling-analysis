from revarq.application.pr_edge_job import PullRequestEdgeJob, edge_unit
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from tests.fakes.contract_builders import pull_request_record, repo
from tests.fakes.detail_builders import file_row


def _job(*files: tuple[str, FileStatus | None, str | None]) -> PullRequestEdgeJob:
    rows = tuple(
        file_row(1, path, status=status, previous_path=previous) for path, status, previous in files
    )
    return PullRequestEdgeJob(pull_request_record(1), rows)


def test_the_unit_is_the_repository_and_the_number() -> None:
    assert edge_unit(repo("a/b"), 12) == "a__b#12"
    assert _job().unit == "o__r#1"


def test_commits_are_the_first_parent_and_the_merge_commit_of_pr_dados() -> None:
    job = _job()

    assert job.parent_commit == job.pr.parent_sha.value
    assert job.merge_commit == job.pr.merge_commit_sha.value


def test_a_modified_file_is_read_at_both_commits() -> None:
    job = _job(("a.py", FileStatus.MODIFIED, None))

    assert (job.parent_paths(), job.merge_paths()) == (("a.py",), ("a.py",))


def test_an_added_or_copied_file_exists_only_after() -> None:
    job = _job(("a.py", FileStatus.ADDED, None), ("c.py", FileStatus.COPIED, "orig.py"))

    assert job.parent_paths() == ()
    assert job.merge_paths() == ("a.py", "c.py")


def test_a_removed_file_exists_only_before() -> None:
    job = _job(("a.py", FileStatus.REMOVED, None))

    assert (job.parent_paths(), job.merge_paths()) == (("a.py",), ())


def test_a_renamed_file_is_the_old_path_before_and_the_new_path_after() -> None:
    job = _job(("new.py", FileStatus.RENAMED, "old.py"))

    assert (job.parent_paths(), job.merge_paths()) == (("old.py",), ("new.py",))


def test_an_unknown_status_is_read_at_both_commits() -> None:
    job = _job(("a.py", None, None))

    assert (job.parent_paths(), job.merge_paths()) == (("a.py",), ("a.py",))


def test_the_touched_modules_come_from_the_frozen_layout_including_the_old_path() -> None:
    layout = FrozenLayout(
        Language.PYTHON,
        ("pkg",),
        (
            FrozenModule("core", "pkg", ModuleRule.PYTHON_CORE),
            FrozenModule("pkg.api", "pkg/api", ModuleRule.PYTHON_SUBPACKAGE),
        ),
    )
    job = _job(
        ("pkg/api/x.py", FileStatus.RENAMED, "pkg/old.py"), ("pkg/z.py", FileStatus.ADDED, None)
    )

    assert job.touched_modules(layout) == ("core", "pkg.api")


def test_a_renamed_file_without_previous_path_is_unresolved() -> None:
    job = _job(
        ("new.py", FileStatus.RENAMED, None),
        ("known.py", FileStatus.RENAMED, "was.py"),
        ("m.py", FileStatus.MODIFIED, None),
    )

    assert job.unresolved_renames() == ("new.py",)


def test_previous_paths_from_git_complete_only_the_renamed_files_that_lack_one() -> None:
    job = _job(
        ("new.py", FileStatus.RENAMED, None),
        ("known.py", FileStatus.RENAMED, "was.py"),
        ("m.py", FileStatus.MODIFIED, None),
        ("c.py", FileStatus.COPIED, None),
    )

    resolved = job.with_previous_paths(
        {"new.py": "old.py", "known.py": "other.py", "m.py": "x.py", "c.py": "orig.py"}
    )

    assert [(file.path, file.previous_path) for file in resolved.files] == [
        ("new.py", "old.py"),
        ("known.py", "was.py"),
        ("m.py", None),
        ("c.py", None),
    ]
    assert resolved.parent_paths() == ("m.py", "old.py", "was.py")
    assert resolved.unresolved_renames() == ()
    assert job.unresolved_renames() == ("new.py",)


def test_a_rename_that_git_does_not_know_stays_unresolved() -> None:
    job = _job(("new.py", FileStatus.RENAMED, None))

    assert job.with_previous_paths({"elsewhere.py": "old.py"}).unresolved_renames() == ("new.py",)
