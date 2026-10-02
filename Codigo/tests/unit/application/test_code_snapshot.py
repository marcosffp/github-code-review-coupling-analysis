from pathlib import Path

from revarq.application.code_snapshot import CodeSnapshot, take_snapshot
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.rules.python_production_files import PythonProductionFiles

_REPO = RepoId("octo", "alpha")
_SHA = Sha("a" * 40)
_ROOT = Path("/work/alpha")
_FILES = ("src/app/main.py", "tests/test_main.py")


class _Calls:
    def __init__(self) -> None:
        self.log: list[str] = []


class _Checkout:
    def __init__(self, calls: _Calls) -> None:
        self._calls = calls

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        self._calls.log.append(f"checkout {repo} {sha}")
        return _ROOT

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        self._calls.log.append(f"tracked_files {path}")
        return _FILES


class _Detector:
    def __init__(self, calls: _Calls, layout: ModuleLayout) -> None:
        self._calls = calls
        self._layout = layout

    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        self._calls.log.append(f"detect {root} {files}")
        return self._layout


def _snapshot(layout: ModuleLayout) -> tuple[CodeSnapshot, _Calls]:
    calls = _Calls()
    snapshot = take_snapshot(
        _Checkout(calls), _Detector(calls, layout), PythonProductionFiles(), _REPO, _SHA
    )
    return snapshot, calls


def test_take_snapshot_calls_checkout_then_files_then_detector() -> None:
    _, calls = _snapshot(ModuleLayout({"src/app": "app"}))

    assert calls.log == [
        f"checkout {_REPO} {_SHA}",
        f"tracked_files {_ROOT}",
        f"detect {_ROOT} {_FILES}",
    ]


def test_snapshot_carries_root_and_files() -> None:
    snapshot, _ = _snapshot(ModuleLayout({"src/app": "app"}))

    assert snapshot.root == _ROOT
    assert snapshot.files == _FILES


def test_layout_drops_modules_without_production_files() -> None:
    layout = ModuleLayout({"src/app": "app", "tests": "tests"})

    snapshot, _ = _snapshot(layout)

    assert dict(snapshot.layout.roots) == {"src/app": "app"}
