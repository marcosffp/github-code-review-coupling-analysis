"""Extrator de dependências Python arquivo a arquivo com o grimp, via worker."""

import importlib.metadata
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from revarq.domain.errors import PermanentError
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.rules.python_root_packages import PythonPackage, python_root_packages
from revarq.ports.command_runner import CommandRunner

__all__ = ["GrimpExtractor"]

_WORKER_MODULE = "revarq.adapters.extractors.grimp_worker"


class GrimpExtractor:
    def __init__(
        self,
        runner: CommandRunner,
        python: str = sys.executable,
        *,
        timeout_seconds: float,
    ) -> None:
        self._runner = runner
        self._python = python
        self._timeout_seconds = timeout_seconds

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        packages = python_root_packages(files)
        if not packages:
            return Extraction(f"grimp {importlib.metadata.version('grimp')}", ())
        # cwd fora do checkout: o código do repositório nunca entra no sys.path do worker.
        with tempfile.TemporaryDirectory(prefix="revarq-grimp-") as isolated:
            result = self._runner.run(
                self._command(root, packages), Path(isolated), self._timeout_seconds
            )
        document = _document(result.stdout)
        return Extraction(
            f"grimp {_version(document)}",
            _edges(document.get("edges")),
            _skipped(document),
            _unparsed(document),
            _scanned(document),
        )

    def _command(self, root: Path, packages: tuple[PythonPackage, ...]) -> list[str]:
        return [
            self._python,
            "-P",
            "-m",
            _WORKER_MODULE,
            str(root),
            *(f"{package.name}={package.path}" for package in packages),
        ]


def _document(stdout: str) -> dict[str, Any]:
    try:
        document = json.loads(stdout)
    except ValueError as error:
        raise PermanentError(f"invalid grimp worker output: {error}") from error
    if not isinstance(document, dict):
        raise PermanentError("invalid grimp worker output: top level is not an object")
    return document


def _unparsed(document: dict[str, Any]) -> tuple[str, ...]:
    raw = document.get("unparsed", [])
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise PermanentError("invalid grimp worker output: bad 'unparsed'")
    return tuple(raw)


def _scanned(document: dict[str, Any]) -> int:
    scanned = document.get("scanned", 0)
    if not isinstance(scanned, int) or isinstance(scanned, bool) or scanned < 0:
        raise PermanentError("invalid grimp worker output: bad 'scanned'")
    return scanned


def _version(document: dict[str, Any]) -> str:
    version = document.get("grimp_version")
    if not isinstance(version, str) or not version:
        raise PermanentError("invalid grimp worker output: missing 'grimp_version'")
    return version


def _skipped(document: dict[str, Any]) -> int:
    skipped = document.get("skipped")
    if not isinstance(skipped, int) or isinstance(skipped, bool) or skipped < 0:
        raise PermanentError("invalid grimp worker output: bad 'skipped'")
    return skipped


def _edges(raw: object) -> tuple[FileEdge, ...]:
    if not isinstance(raw, list):
        raise PermanentError("invalid grimp worker output: 'edges' is not a list")
    return tuple(sorted({_edge(item) for item in raw}))


def _edge(item: Any) -> FileEdge:
    if not (isinstance(item, list) and len(item) == 2 and all(isinstance(p, str) for p in item)):  # noqa: PLR2004
        raise PermanentError(f"invalid grimp worker output: bad edge {item!r}")
    return FileEdge(item[0], item[1])
