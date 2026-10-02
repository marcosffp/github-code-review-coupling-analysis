import ast
from pathlib import Path

import pytest

_SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src" / "revarq"

_LAYERS = ("domain", "ports", "application", "adapters", "factories", "config", "cli")

_NUMERIC_LIBRARIES = ("numpy", "pandas", "scipy", "statsmodels", "matplotlib")

_FORBIDDEN_IMPORTS: dict[str, tuple[str, ...]] = {
    "domain": (
        "revarq.ports",
        "revarq.application",
        "revarq.adapters",
        "revarq.factories",
        "revarq.config",
        "revarq.cli",
        *_NUMERIC_LIBRARIES,
    ),
    "ports": (
        "revarq.application",
        "revarq.adapters",
        "revarq.factories",
        "revarq.config",
        "revarq.cli",
        *_NUMERIC_LIBRARIES,
    ),
    "application": (
        "revarq.adapters",
        "revarq.factories",
        "revarq.config",
        "revarq.cli",
        *_NUMERIC_LIBRARIES,
    ),
    "adapters": ("revarq.application", "revarq.factories", "revarq.cli"),
}


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
            if node.module == "revarq":
                modules.update(f"revarq.{alias.name}" for alias in node.names)
    return modules


def _is_forbidden(module: str, forbidden: tuple[str, ...]) -> bool:
    return any(module == package or module.startswith(package + ".") for package in forbidden)


def _violations(layer: str, forbidden: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for path in sorted((_SOURCE_ROOT / layer).rglob("*.py")):
        for module in sorted(_imported_modules(path)):
            if _is_forbidden(module, forbidden):
                found.append(f"{path.relative_to(_SOURCE_ROOT)} imports {module}")
    return found


@pytest.mark.parametrize("layer", _LAYERS)
def test_every_layer_is_a_package(layer: str) -> None:
    assert (_SOURCE_ROOT / layer / "__init__.py").is_file()


@pytest.mark.parametrize(("layer", "forbidden"), sorted(_FORBIDDEN_IMPORTS.items()))
def test_layer_respects_dependency_rule(layer: str, forbidden: tuple[str, ...]) -> None:
    assert _violations(layer, forbidden) == []


def _write(tmp_path: Path, source: str) -> Path:
    path = tmp_path / "module.py"
    path.write_text(source, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from revarq import adapters\n", "revarq.adapters"),
        ("import revarq.adapters.x\n", "revarq.adapters.x"),
        ("from revarq.adapters.x import y\n", "revarq.adapters.x"),
    ],
)
def test_imported_modules_reports_every_import_form(
    tmp_path: Path, source: str, expected: str
) -> None:
    assert expected in _imported_modules(_write(tmp_path, source))


@pytest.mark.parametrize(
    ("module", "expected"),
    [
        ("revarq.ports", True),
        ("revarq.ports.sub", True),
        ("revarq.portsfoo", False),
        ("revarq.domain", False),
    ],
)
def test_is_forbidden_matches_on_package_boundary(module: str, expected: bool) -> None:
    assert _is_forbidden(module, ("revarq.ports",)) is expected


def test_violations_reports_forbidden_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layer = tmp_path / "domain"
    layer.mkdir()
    (layer / "bad.py").write_text("from revarq import adapters\n", encoding="utf-8")
    monkeypatch.setattr("tests.unit.test_architecture._SOURCE_ROOT", tmp_path)

    assert _violations("domain", ("revarq.adapters",)) == ["domain/bad.py imports revarq.adapters"]
