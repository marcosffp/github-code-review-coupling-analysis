import json
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path

import grimp
import pytest

from revarq.adapters.extractors import grimp_worker
from revarq.adapters.extractors.grimp_worker import collect_edges, main
from revarq.domain.errors import PermanentError
from revarq.domain.rules.python_root_packages import PythonPackage


@pytest.fixture(autouse=True)
def _restore_import_state() -> Iterator[None]:
    """O worker mexe em ``sys.path`` e importa pacotes de fixture; desfaz tudo ao fim."""
    path, modules = list(sys.path), set(sys.modules)
    yield
    sys.path[:] = path
    for name in set(sys.modules) - modules:
        del sys.modules[name]


def _write(root: Path, relative: str, content: str = "") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _collect(root: Path, *packages: PythonPackage) -> list[tuple[str, str]]:
    """``collect_edges`` supõe ``sys.path`` pronto; aqui o teste faz o papel do ``main``."""
    for package in packages:
        sys.path.insert(0, str((root / package.path).parent))
    return collect_edges(root, packages).edges


def _minimal_package(root: Path, base: str = "pkg") -> None:
    _write(root, f"{base}/__init__.py")
    _write(root, f"{base}/a.py", "import json\nfrom pkg import b\n")
    _write(root, f"{base}/b.py")
    _write(root, f"{base}/sub/__init__.py", "from pkg import a\n")


_EXPECTED = [
    ("pkg/a.py", "pkg/b.py"),
    ("pkg/sub/__init__.py", "pkg/a.py"),
]


def test_collects_file_edges_and_ignores_external_imports(tmp_path: Path) -> None:
    _minimal_package(tmp_path)

    edges = _collect(tmp_path, PythonPackage("pkg", "pkg"))

    assert edges == _EXPECTED


def test_package_in_src_uses_the_repository_relative_path(tmp_path: Path) -> None:
    _minimal_package(tmp_path, base="src/pkg")

    edges = _collect(tmp_path, PythonPackage("pkg", "src/pkg"))

    assert edges == [(f"src/{s}", f"src/{t}") for s, t in _EXPECTED]


def test_package_importing_a_subpackage_resolves_to_its_init(tmp_path: Path) -> None:
    _write(tmp_path, "pkg/__init__.py")
    _write(tmp_path, "pkg/a.py", "from pkg import sub\n")
    _write(tmp_path, "pkg/sub/__init__.py")

    edges = _collect(tmp_path, PythonPackage("pkg", "pkg"))

    assert edges == [("pkg/a.py", "pkg/sub/__init__.py")]


def test_main_prints_the_edges_as_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _minimal_package(tmp_path)

    code = main([str(tmp_path), "pkg=pkg"])

    assert code == 0
    assert json.loads(capsys.readouterr().out) == {
        "edges": [list(edge) for edge in _EXPECTED],
        "grimp_version": grimp.__version__,
        "skipped": 0,
        "unparsed": [],
        "scanned": 4,
    }


@pytest.mark.parametrize(
    "argv",
    [[], ["root"], ["root", "no-equals"], ["root", "=path"], ["root", "name="]],
)
def test_main_rejects_invalid_arguments(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv) == 2
    assert "usage" in capsys.readouterr().err


def test_package_wins_over_a_module_with_the_same_name(tmp_path: Path) -> None:
    _write(tmp_path, "pkg/__init__.py")
    _write(tmp_path, "pkg/a.py", "from pkg import foo\n")
    _write(tmp_path, "pkg/foo.py")
    _write(tmp_path, "pkg/foo/__init__.py")

    edges = _collect(tmp_path, PythonPackage("pkg", "pkg"))

    assert edges == [("pkg/a.py", "pkg/foo/__init__.py")]


def test_counts_modules_without_a_python_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _minimal_package(tmp_path)
    package = PythonPackage("pkg", "pkg")
    sys.path.insert(0, str(tmp_path))
    real = grimp_worker._module_file
    monkeypatch.setattr(
        grimp_worker,
        "_module_file",
        lambda root, packages, module: None if module == "pkg.b" else real(root, packages, module),
    )

    collected = collect_edges(tmp_path, [package])

    assert collected.edges == [("pkg/sub/__init__.py", "pkg/a.py")]
    assert collected.skipped == 1


def test_root_package_shadowed_by_a_loaded_module_is_an_error(tmp_path: Path) -> None:
    _write(tmp_path, "json/__init__.py")

    with pytest.raises(PermanentError, match="json"):
        _collect(tmp_path, PythonPackage("json", "json"))


def test_a_syntax_error_does_not_stop_the_extraction_and_names_the_file(tmp_path: Path) -> None:
    _minimal_package(tmp_path)
    _write(tmp_path, "pkg/bad.py", "def (:\n")
    sys.path.insert(0, str(tmp_path))

    collected = grimp_worker._collect_isolated(tmp_path, [PythonPackage("pkg", "pkg")])

    assert collected.unparsed == ("pkg/bad.py",)
    assert collected.scanned == 5
    assert collected.edges == _EXPECTED


def test_main_reports_the_unparsed_files_as_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _minimal_package(tmp_path)
    _write(tmp_path, "pkg/bad.py", "def (:\n")

    assert main([str(tmp_path), "pkg=pkg"]) == 0

    document = json.loads(capsys.readouterr().out)
    assert document["unparsed"] == ["pkg/bad.py"]
    assert document["edges"] == [list(edge) for edge in _EXPECTED]


def test_main_exposes_only_the_requested_packages_on_sys_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _minimal_package(tmp_path)
    _write(tmp_path, "textwrap.py", "raise SystemExit('loose repo module')\n")
    seen: dict[str, object] = {}
    real = grimp_worker.collect_edges

    def spy(
        root: Path, packages: Sequence[PythonPackage], locations: object = None
    ) -> grimp_worker.Collected:
        seen["path"] = list(sys.path)
        seen["link"] = Path(sys.path[0], "pkg").resolve()
        seen["names"] = sorted(entry.name for entry in Path(sys.path[0]).iterdir())
        return real(root, packages, locations)  # type: ignore[arg-type]

    monkeypatch.setattr(grimp_worker, "collect_edges", spy)

    assert main([str(tmp_path), "pkg=pkg"]) == 0

    assert str(tmp_path) not in seen["path"]  # type: ignore[operator]
    assert seen["link"] == (tmp_path / "pkg").resolve()
    assert seen["names"] == ["pkg"]
