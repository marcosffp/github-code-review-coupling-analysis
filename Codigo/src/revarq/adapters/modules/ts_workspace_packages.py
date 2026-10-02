"""Pacotes de workspace TypeScript (npm/yarn, pnpm e lerna) e seus arquivos de entrada."""

import json
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path

from revarq.adapters.modules.pnpm_workspace import PNPM_FILE, pnpm_patterns
from revarq.adapters.modules.ts_package_entry import optional_string, resolve_entry
from revarq.adapters.modules.workspace_globs import expand_braces, select_directories
from revarq.domain.errors import PermanentError

__all__ = ["WorkspacePackage", "workspace_packages"]

_PACKAGE_JSON = "package.json"
_LERNA_FILE = "lerna.json"
_LERNA_DEFAULT = ("packages/*",)


@dataclass(frozen=True, slots=True)
class WorkspacePackage:
    name: str | None
    path: str
    entry: str | None


def workspace_packages(root: Path, files: Collection[str]) -> tuple[WorkspacePackage, ...]:
    """Pacotes do workspace declarado na raiz, ordenados por caminho.

    Sem workspace o resultado é vazio. Arquivo inválido levanta ``PermanentError``
    com o caminho do arquivo.
    """
    tracked = frozenset(files)
    patterns = _workspace_patterns(root, tracked)
    selected = select_directories(patterns, _package_directories(tracked))
    return tuple(_read_package(root, directory, tracked) for directory in sorted(selected))


def _workspace_patterns(root: Path, tracked: frozenset[str]) -> tuple[str, ...]:
    patterns: list[str] = []
    if _PACKAGE_JSON in tracked:
        npm = _npm_patterns(_read_json_object(root, _PACKAGE_JSON))
        patterns.extend(_expanded(npm, _PACKAGE_JSON))
    if PNPM_FILE in tracked:
        pnpm = pnpm_patterns(_read_text(root, PNPM_FILE))
        patterns.extend(_expanded(pnpm, PNPM_FILE))
    if _LERNA_FILE in tracked:
        patterns.extend(_lerna_patterns(_read_json_object(root, _LERNA_FILE), patterns))
    return tuple(dict.fromkeys(patterns))


def _expanded(patterns: Iterable[str], filename: str) -> list[str]:
    return [expanded for pattern in patterns for expanded in expand_braces(pattern, filename)]


def _npm_patterns(manifest: dict[str, object]) -> list[str]:
    declared = manifest.get("workspaces")
    if isinstance(declared, dict):
        declared = declared.get("packages")
    if declared is None:
        return []
    return _string_list(declared, _PACKAGE_JSON, "workspaces")


def _lerna_patterns(config: dict[str, object], others: list[str]) -> list[str]:
    declared = config.get("packages")
    if declared is None:
        return [] if others else list(_LERNA_DEFAULT)
    return _expanded(_string_list(declared, _LERNA_FILE, "packages"), _LERNA_FILE)


def _string_list(value: object, filename: str, field: str) -> list[str]:
    if isinstance(value, list):
        items = [item for item in value if isinstance(item, str)]
        if len(items) == len(value):
            return items
    raise PermanentError(f"{filename}: {field!r} must be a list of strings")


def _package_directories(tracked: Collection[str]) -> frozenset[str]:
    suffix = f"/{_PACKAGE_JSON}"
    return frozenset(path.removesuffix(suffix) for path in tracked if path.endswith(suffix))


def _read_package(root: Path, directory: str, tracked: frozenset[str]) -> WorkspacePackage:
    manifest_path = f"{directory}/{_PACKAGE_JSON}"
    manifest = _read_json_object(root, manifest_path)
    name = optional_string(manifest, "name", manifest_path)
    return WorkspacePackage(
        name, directory, resolve_entry(manifest, manifest_path, directory, tracked)
    )


def _read_text(root: Path, relative: str) -> str:
    try:
        return (root / relative).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise PermanentError(f"{relative}: cannot read file: {error}") from error


def _read_json_object(root: Path, relative: str) -> dict[str, object]:
    try:
        data = json.loads(_read_text(root, relative))
    except json.JSONDecodeError as error:
        raise PermanentError(f"{relative}: invalid JSON: {error}") from error
    if not isinstance(data, dict):
        raise PermanentError(f"{relative}: expected a JSON object")
    return data
