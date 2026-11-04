from pathlib import Path

import pytest

from revarq.application.selection.candidate_structure import (
    CandidateStructureAssessor,
    production_lines,
)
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


def test_production_lines_counts_a_last_line_without_a_newline(tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "a.py").write_bytes(b"x = 1\ny = 2\n")
    (tmp_path / "b.py").write_bytes(b"z = 3")
    (tmp_path / "empty.py").write_bytes(b"")

    assert production_lines(tmp_path, ["a.py", "b.py", "empty.py"]) == 3


def test_production_lines_is_unknown_when_a_file_cannot_be_read(tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "a.py").write_bytes(b"x\n")

    assert production_lines(tmp_path, ["a.py", "missing.py"]) is None


class _MaterializingCheckout(_Checkout):
    """Como o clone real: uma só pasta, cuja árvore passa a ser a do último commit pedido."""

    def __init__(
        self, root: Path, files: dict[str, tuple[str, ...]], lines: dict[str, int]
    ) -> None:
        super().__init__(root, files)
        self.lines = lines

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        path = super().checkout(repo, sha)
        for old in path.rglob("*.py"):
            old.unlink()
        for name in self.files[sha.value]:
            target = path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x\n" * self.lines[f"{sha.value}:{name}"])
        return path


def test_production_loc_is_counted_on_the_last_snapshot_not_on_whatever_was_checked_out_after(
    tmp_path: Path,
) -> None:
    files = {
        LAST.value: ("pkg/a/x.py", "pkg/b/z.py"),
        FIRST.value: ("pkg/a/x.py",),
        PARENT.value: (),
        MERGE.value: (),
    }
    lines = {
        f"{LAST.value}:pkg/a/x.py": 30,
        f"{LAST.value}:pkg/b/z.py": 12,
        f"{FIRST.value}:pkg/a/x.py": 7,
    }
    checkout = _MaterializingCheckout(tmp_path, files, lines)
    layouts = _Layouts(checkout)
    clock = FakeClock()
    extractor = _Extractor(clock, {LAST.value: 1.0, FIRST.value: 1.0}, checkout)
    assessor = CandidateStructureAssessor(
        checkout=checkout,
        layouts=lambda language: layouts,
        extractors=lambda language: extractor,
        diff_lister=_Diff(LISTED),
        clock=clock,
    )

    result = assessor.assess(_probe())

    assert result.failure is None
    assert result.measures is not None
    assert result.measures.production_loc == 42  # 30 + 12 do último snapshot, não 7 do primeiro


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
