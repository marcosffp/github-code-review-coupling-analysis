"""Arquivo de entrada TypeScript de um pacote, a partir do seu ``package.json``."""

import posixpath
from collections.abc import Iterable, Mapping

from revarq.domain.errors import PermanentError

__all__ = ["optional_string", "resolve_entry"]

_ENTRY_FIELDS = ("source", "types", "typings", "main")
_FALLBACK_ENTRIES = ("src/index.ts", "src/index.tsx", "src/index.mts", "index.ts")
_MAPPED_DIRECTORIES = frozenset({"dist", "lib"})
_SOURCE_EXTENSIONS = (".ts", ".tsx")
_RAW_SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
_DECLARATION_SUFFIXES = (".d.ts", ".d.mts", ".d.cts")
_STRIPPED_SUFFIXES = (
    *_DECLARATION_SUFFIXES,
    ".js",
    ".mjs",
    ".cjs",
    ".jsx",
    ".tsx",
    ".mts",
    ".cts",
    ".ts",
)
_EXPORT_CONDITIONS = ("types", "import", "default")
_EXPORTS_ROOT = "."
_MAX_CONDITION_DEPTH = 1


def optional_string(manifest: Mapping[str, object], field: str, filename: str) -> str | None:
    """Valor do campo quando presente; um valor que não é texto é ``PermanentError``."""
    if field not in manifest:
        return None
    value = manifest[field]
    if not isinstance(value, str):
        raise PermanentError(f"{filename}: {field!r} must be a string")
    return value


def resolve_entry(
    manifest: Mapping[str, object], filename: str, directory: str, tracked: frozenset[str]
) -> str | None:
    """Primeiro arquivo rastreado entre os candidatos de entrada, na ordem da especificação.

    Fontes TypeScript vêm antes de qualquer arquivo declarado cru, e declarações
    (``.d.ts``) ou artefatos de build nunca são escolhidos.
    """
    declared = _declared_paths(manifest, filename)
    candidates = (
        *_source_candidates(declared),
        *_FALLBACK_ENTRIES,
        *_raw_candidates(declared),
    )
    for candidate in candidates:
        path = posixpath.join(directory, candidate)
        if path in tracked:
            return path
    return None


def _declared_paths(manifest: Mapping[str, object], filename: str) -> list[str]:
    raw = list(_export_targets(manifest.get("exports")))
    for field in _ENTRY_FIELDS:
        value = optional_string(manifest, field, filename)
        if value is not None:
            raw.append(value)
    return [path for path in map(_relative, raw) if path is not None]


def _relative(declared: str) -> str | None:
    relative = posixpath.normpath(declared)
    if relative.split("/")[0] == ".." or posixpath.isabs(relative):
        return None
    return relative


def _export_targets(exports: object) -> Iterable[str]:
    if isinstance(exports, str):
        yield exports
    elif isinstance(exports, dict):
        target = exports.get(_EXPORTS_ROOT) if _EXPORTS_ROOT in exports else exports
        yield from _condition_targets(target, 0)


def _condition_targets(value: object, depth: int) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for condition in _EXPORT_CONDITIONS:
            yield from _condition_value(value.get(condition), depth)


def _condition_value(value: object, depth: int) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict) and depth < _MAX_CONDITION_DEPTH:
        yield from _condition_targets(value, depth + 1)


def _source_candidates(paths: Iterable[str]) -> Iterable[str]:
    for path in paths:
        base = _without_suffix(path)
        for stem in dict.fromkeys((_map_to_src(base), base)):
            for extension in _SOURCE_EXTENSIONS:
                yield stem + extension


def _raw_candidates(paths: Iterable[str]) -> Iterable[str]:
    return (
        path
        for path in paths
        if path.endswith(_RAW_SUFFIXES) and not path.endswith(_DECLARATION_SUFFIXES)
    )


def _without_suffix(path: str) -> str:
    for suffix in _STRIPPED_SUFFIXES:
        if path.endswith(suffix):
            return path.removesuffix(suffix)
    return path


def _map_to_src(path: str) -> str:
    first, separator, rest = path.partition("/")
    if separator and first in _MAPPED_DIRECTORIES:
        return f"src/{rest}"
    return path
