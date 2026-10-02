from pathlib import Path

import pytest

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.ports.dependency_extractor import DependencyExtractor
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.repository_checkout import RepositoryCheckout
from tests.fakes.fake_local_code import FakeCheckout, FakeExtractor, FakeLayoutDetector

_REPO = RepoId("psf", "requests")
_SHA = Sha("a" * 40)
_UNKNOWN_SHA = Sha("b" * 40)
_OTHER_SHA = Sha("c" * 40)
_ROOT = Path(f"/fake/{_REPO}/{_SHA}")
_EDGE = FileEdge("pkg/a.py", "pkg/b.py")


def test_checkout_returns_fake_path_and_records_the_call() -> None:
    fake = FakeCheckout({(_REPO, _SHA): ["pkg/b.py", "pkg/a.py"]})
    port: RepositoryCheckout = fake

    assert port.checkout(_REPO, _SHA) == _ROOT
    assert fake.calls == [(_REPO, _SHA)]


def test_checkout_of_unknown_sha_is_permanent_error() -> None:
    fake = FakeCheckout({(_REPO, _SHA): []})

    with pytest.raises(PermanentError, match="unknown commit"):
        fake.checkout(_REPO, _UNKNOWN_SHA)
    assert fake.calls == [(_REPO, _UNKNOWN_SHA)]


def test_tracked_files_are_sorted_and_come_from_the_checked_out_sha() -> None:
    fake = FakeCheckout({(_REPO, _SHA): ["pkg/b.py", "pkg/a.py"]})
    root = fake.checkout(_REPO, _SHA)

    assert fake.tracked_files(root) == ("pkg/a.py", "pkg/b.py")


def test_tracked_files_of_unknown_path_is_permanent_error() -> None:
    fake = FakeCheckout({})

    with pytest.raises(PermanentError, match="unknown checkout"):
        fake.tracked_files(Path("/fake/other"))


def test_extractor_returns_edges_with_tool_and_records_the_call() -> None:
    fake = FakeExtractor({_ROOT: [_EDGE]})
    port: DependencyExtractor = fake

    extraction = port.extract(_ROOT, ("pkg/a.py",))

    assert extraction == Extraction("fake 1.0", (_EDGE,))
    assert fake.calls == [(_ROOT, ("pkg/a.py",))]


def test_extractor_uses_the_given_tool_name() -> None:
    fake = FakeExtractor({_ROOT: []}, tool="depends 0.9.7")

    assert fake.extract(_ROOT, ()).tool == "depends 0.9.7"


def test_extractor_raises_the_configured_failure() -> None:
    fake = FakeExtractor({_ROOT: [_EDGE]}, failures={_ROOT: PermanentError("tool crashed")})

    with pytest.raises(PermanentError, match="tool crashed"):
        fake.extract(_ROOT, ())
    assert fake.calls == [(_ROOT, ())]


def test_extractor_of_unknown_root_is_permanent_error() -> None:
    fake = FakeExtractor({})

    with pytest.raises(PermanentError, match="unknown checkout"):
        fake.extract(_ROOT, ())


def test_layout_detector_returns_layout_and_records_the_call() -> None:
    layout = ModuleLayout({"pkg": "pkg"})
    fake = FakeLayoutDetector({_ROOT: layout})
    port: ModuleLayoutDetector = fake

    assert port.detect(_ROOT, ("pkg/a.py",)) == layout
    assert fake.calls == [(_ROOT, ("pkg/a.py",))]


def test_layout_detector_of_unknown_root_is_permanent_error() -> None:
    fake = FakeLayoutDetector({})

    with pytest.raises(PermanentError, match="unknown checkout"):
        fake.detect(_ROOT, ())


def test_a_new_checkout_of_the_repo_invalidates_the_earlier_path() -> None:
    fake = FakeCheckout({(_REPO, _SHA): ["a.py"], (_REPO, _OTHER_SHA): ["b.py"]})
    first = fake.checkout(_REPO, _SHA)

    second = fake.checkout(_REPO, _OTHER_SHA)

    assert fake.tracked_files(second) == ("b.py",)
    with pytest.raises(PermanentError, match="unknown checkout"):
        fake.tracked_files(first)


def test_checkouts_of_different_repos_do_not_invalidate_each_other() -> None:
    other_repo = RepoId("pallets", "flask")
    fake = FakeCheckout({(_REPO, _SHA): ["a.py"], (other_repo, _SHA): ["b.py"]})
    first = fake.checkout(_REPO, _SHA)

    fake.checkout(other_repo, _SHA)

    assert fake.tracked_files(first) == ("a.py",)


@pytest.mark.parametrize("bad_path", ["/abs.py", "a//b.py", "./a.py", "a/../b.py", "a\\b.py", ""])
def test_checkout_rejects_non_canonical_file_paths(bad_path: str) -> None:
    with pytest.raises(ContractViolation):
        FakeCheckout({(_REPO, _SHA): [bad_path]})
