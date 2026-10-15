from pathlib import Path

import pytest

from revarq.application.selection.candidate_structure import CandidateStructureAssessor
from revarq.application.selection.structure_probe import PilotPullRequest, StructureProbe
from revarq.domain.errors import ConfigurationError, ContractViolation, PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.frozen_layout import FrozenLayout, FrozenModule
from revarq.domain.models.language import Language
from revarq.domain.models.module_rule import ModuleRule
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_extraction import SnapshotExtraction
from tests.fakes.fake_clock import FakeClock

REPO = RepoId("o", "r")
FIRST, LAST = Sha("1" * 40), Sha("2" * 40)
PARENT, MERGE = Sha("3" * 40), Sha("4" * 40)
LISTED = frozenset({"pkg/a/x.py"})


class _Checkout:
    def __init__(self, root: Path, files: dict[str, tuple[str, ...]]) -> None:
        self.root = root
        self.files = files
        self.current = ""
        self.fail_on: str | None = None

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        if sha.value == self.fail_on:
            raise PermanentError("unknown sha")
        self.current = sha.value
        return self.root

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return self.files[self.current]


class _Layouts:
    def __init__(self, checkout: _Checkout) -> None:
        self.checkout = checkout
        self.seen_at = ""

    def build(self, root: Path, files: tuple[str, ...]) -> FrozenLayout:
        self.seen_at = self.checkout.current
        rule = ModuleRule.PYTHON_SUBPACKAGE
        return FrozenLayout(
            Language.PYTHON,
            ("pkg",),
            (FrozenModule("a", "pkg/a", rule), FrozenModule("b", "pkg/b", rule)),
        )


class _Extractor:
    def __init__(self, clock: FakeClock, seconds: dict[str, float], checkout: _Checkout) -> None:
        self.clock = clock
        self.seconds = seconds
        self.checkout = checkout
        self.fail = False
        self.failure_message = "grimp crashed"

    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        if self.fail:
            raise PermanentError(self.failure_message)
        self.clock.advance(self.seconds[self.checkout.current])
        return SnapshotExtraction("grimp", (FileEdge("pkg/a/x.py", "pkg/b/z.py"),), ())


class _Diff:
    def __init__(self, paths: frozenset[str]) -> None:
        self.paths = paths

    def changed_paths(self, repo_dir: Path, parent: str, merge: str) -> frozenset[str]:
        return self.paths


def _assessor(
    tmp_path: Path, *, diff: frozenset[str] = LISTED, seconds: tuple[float, float] = (5.0, 7.0)
) -> tuple[CandidateStructureAssessor, _Checkout, _Layouts, _Extractor]:
    files = {
        LAST.value: ("pkg/a/x.py", "pkg/b/z.py"),
        FIRST.value: ("pkg/a/x.py",),
        PARENT.value: (),
        MERGE.value: (),
    }
    checkout = _Checkout(tmp_path, files)
    layouts = _Layouts(checkout)
    clock = FakeClock()
    extractor = _Extractor(clock, {LAST.value: seconds[0], FIRST.value: seconds[1]}, checkout)
    assessor = CandidateStructureAssessor(
        checkout=checkout,
        layouts=lambda language: layouts,
        extractors=lambda language: extractor,
        diff_lister=_Diff(diff),
        clock=clock,
    )
    return assessor, checkout, layouts, extractor


def _probe(prs: int = 2) -> StructureProbe:
    pull_requests = tuple(PilotPullRequest(PARENT, MERGE, LISTED) for _ in range(prs))
    return StructureProbe(REPO, Language.PYTHON, FIRST, LAST, pull_requests)


def test_measures_the_last_snapshot_and_keeps_the_slowest_extraction(tmp_path: Path) -> None:
    assessor, _, layouts, _ = _assessor(tmp_path)

    measures = assessor.assess(_probe()).measures

    assert measures is not None
    assert measures.module_count == 2
    assert measures.extraction_seconds == 7.0
    assert (measures.diff_checked, measures.diff_matches) == (2, 2)
    assert layouts.seen_at == LAST.value  # o layout é construído com o último snapshot em disco
    assert measures.retained_modules == 1


def test_a_diff_that_differs_from_the_listed_files_counts_as_a_mismatch(tmp_path: Path) -> None:
    assessor, *_ = _assessor(tmp_path, diff=frozenset({"pkg/a/x.py", "extra.py"}))

    measures = assessor.assess(_probe()).measures

    assert measures is not None
    assert (measures.diff_checked, measures.diff_matches) == (2, 0)


def test_a_pull_request_that_cannot_be_checked_out_is_a_mismatch(tmp_path: Path) -> None:
    assessor, checkout, *_ = _assessor(tmp_path)
    checkout.fail_on = MERGE.value

    measures = assessor.assess(_probe()).measures

    assert measures is not None
    assert measures.diff_matches == 0


def test_an_extractor_failure_becomes_a_failed_assessment(tmp_path: Path) -> None:
    assessor, _, _, extractor = _assessor(tmp_path)
    extractor.fail = True

    assessment = assessor.assess(_probe())

    assert (assessment.measures, assessment.failure) == (None, "grimp crashed")


def test_a_checkout_failure_becomes_a_failed_assessment(tmp_path: Path) -> None:
    assessor, checkout, *_ = _assessor(tmp_path)
    checkout.fail_on = LAST.value

    assert assessor.assess(_probe()).failure == "unknown sha"


def test_a_probe_needs_at_least_one_pull_request() -> None:
    with pytest.raises(ContractViolation):
        _probe(prs=0)


_EBADENGINE = (
    "npx exited with 1: npm warn EBADENGINE Unsupported engine {\n"
    "Your node version (25.6.1) is not supported by dependency-cruiser"
)


@pytest.mark.parametrize(
    "message",
    [
        _EBADENGINE,
        "npx exited with 1: Your node version (25.6.1) is not supported",
        "npx exited with 1: npm error code ENOTFOUND registry.npmjs.org",
    ],
)
def test_a_toolchain_failure_aborts_instead_of_rejecting_the_candidate(
    tmp_path: Path, message: str
) -> None:
    assessor, _, _, extractor = _assessor(tmp_path)
    extractor.fail = True
    extractor.failure_message = message

    with pytest.raises(ConfigurationError, match="sem veredito"):
        assessor.assess(_probe())


@pytest.mark.parametrize(
    "message",
    [
        "dependency-cruiser analysed no TypeScript files",
        "invalid dependency-cruiser output: bad 'dependencies'",
        "npx exited with 1: Error: Cannot parse src/a.ts: unexpected token",
        "npx timed out after 600s",
    ],
)
def test_a_legitimate_extraction_failure_is_still_a_rejection(tmp_path: Path, message: str) -> None:
    assessor, _, _, extractor = _assessor(tmp_path)
    extractor.fail = True
    extractor.failure_message = message

    assessment = assessor.assess(_probe())

    assert (assessment.measures, assessment.failure) == (None, message)
