"""Extrator de dependências Java arquivo a arquivo com o Depends."""

import json
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from revarq.domain.errors import ConfigurationError, PermanentError
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.ports.command_runner import CommandRunner

__all__ = ["DependsExtractor"]

_MANIFEST = "META-INF/MANIFEST.MF"
_OUTPUT_NAME = "deps"
_PRIMARY_OUTPUT = f"{_OUTPUT_NAME}.json"
_NAME_VERSION = re.compile(r"(\d+(?:\.\d+)+)")
_DIRECTORY_VERSION = re.compile(r"^depends-(\d+(?:\.\d+)+)$")
_VERSION_HINT = "cannot determine the Depends version; rename the jar to depends-<version>.jar"


class DependsExtractor:
    def __init__(
        self,
        runner: CommandRunner,
        java: str,
        jar: Path,
        heap: str,
        timeout_seconds: float,
    ) -> None:
        self._runner = runner
        self._java = java
        self._jar = jar
        self._heap = heap
        self._timeout_seconds = timeout_seconds

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        del files
        tool = f"depends {_jar_version(self._jar)}"
        with tempfile.TemporaryDirectory(prefix="revarq-depends-") as tmp:
            output_dir = Path(tmp)
            self._runner.run(self._command(root, output_dir), root, self._timeout_seconds)
            document = _read_document(output_dir)
        return Extraction(tool, _edges(document, root))

    def _command(self, root: Path, output_dir: Path) -> list[str]:
        return [
            self._java,
            f"-Xmx{self._heap}",
            "-jar",
            str(self._jar),
            "java",
            str(root),
            _OUTPUT_NAME,
            "-f",
            "json",
            "-g",
            "file",
            "-d",
            str(output_dir),
        ]


def _jar_version(jar: Path) -> str:
    if not jar.is_file():
        raise ConfigurationError(f"extractors.depends_jar not found: {jar}")
    version = _manifest_version(jar) or _name_version(jar) or _directory_version(jar)
    if version is None:
        raise ConfigurationError(_VERSION_HINT)
    return version


def _manifest_version(jar: Path) -> str | None:
    try:
        with zipfile.ZipFile(jar) as archive:
            manifest = archive.read(_MANIFEST).decode("utf-8", errors="replace")
    except (zipfile.BadZipFile, KeyError):
        return None
    for line in manifest.splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip() == "Implementation-Version" and value.strip():
            return value.strip()
    return None


def _name_version(jar: Path) -> str | None:
    match = _NAME_VERSION.search(jar.stem)
    return match.group(1) if match else None


def _directory_version(jar: Path) -> str | None:
    match = _DIRECTORY_VERSION.match(jar.parent.name)
    return match.group(1) if match else None


def _read_document(output_dir: Path) -> dict[str, Any]:
    path = _output_file(output_dir)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise PermanentError(f"invalid Depends output {path.name}: {error}") from error
    if not isinstance(document, dict):
        raise PermanentError("invalid Depends output: top level is not an object")
    return document


def _output_file(output_dir: Path) -> Path:
    primary = output_dir / _PRIMARY_OUTPUT
    if primary.is_file():
        return primary
    candidates = sorted(output_dir.glob("*.json"))
    if len(candidates) != 1:
        raise PermanentError(
            f"Depends produced no usable output: {len(candidates)} json files found"
        )
    return candidates[0]


def _edges(document: dict[str, Any], root: Path) -> tuple[FileEdge, ...]:
    variables = document.get("variables")
    cells = document.get("cells")
    if not isinstance(variables, list) or not isinstance(cells, list):
        raise PermanentError("invalid Depends output: variables and cells must be lists")
    real_root = root.resolve()
    paths = [
        _relative_path(item, real_root) if isinstance(item, str) else None for item in variables
    ]
    if variables and not any(paths):
        raise PermanentError("Depends reported no files inside the repository root")
    edges = {edge for cell in cells if (edge := _cell_edge(cell, paths)) is not None}
    return tuple(sorted(edges))


def _cell_edge(cell: object, paths: list[str | None]) -> FileEdge | None:
    """Aresta da célula; ``None`` se algum extremo caiu fora da raiz (descartado)."""
    if not isinstance(cell, dict):
        raise PermanentError("invalid Depends output: cell is not an object")
    source, target = _lookup(paths, cell.get("src")), _lookup(paths, cell.get("dest"))
    if source is None or target is None or source == target:
        return None
    return FileEdge(source, target)


def _lookup(paths: list[str | None], index: object) -> str | None:
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(paths):
        raise PermanentError(f"invalid Depends output: bad cell index {index!r}")
    return paths[index]


def _relative_path(raw: str, root: Path) -> str | None:
    """Caminho relativo a ``root`` separado por ``/``; ``None`` se estiver fora da raiz."""
    candidate = Path(raw.replace("\\", "/"))
    if candidate.is_absolute():
        try:
            candidate = candidate.relative_to(root)
        except ValueError:
            return None
    parts = PurePosixPath(candidate.as_posix()).parts
    if not parts or ".." in parts:
        return None
    return "/".join(parts)
