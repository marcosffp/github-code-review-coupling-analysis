"""Padrões de glob de workspace: chaves simples, negação, ``**`` e segmentos com ponto."""

import posixpath
from collections.abc import Iterable
from fnmatch import fnmatchcase

from revarq.domain.errors import PermanentError

__all__ = ["expand_braces", "select_directories"]

_NEGATION = "!"
_RECURSIVE = "**"
_NODE_MODULES = "node_modules"
_DOT = "."

_Segments = tuple[str, ...]


def expand_braces(pattern: str, filename: str) -> list[str]:
    """Expande grupos ``{a,b}`` simples; chave aninhada ou malformada é ``PermanentError``."""
    start = pattern.find("{")
    if start == -1:
        _require_no_closing_brace(pattern, filename)
        return [pattern]
    prefix = pattern[:start]
    _require_no_closing_brace(prefix, filename)
    end = _group_end(pattern, start, filename)
    suffix = pattern[end + 1 :]
    options = pattern[start + 1 : end].split(",")
    return [
        expanded
        for option in options
        for expanded in expand_braces(f"{prefix}{option}{suffix}", filename)
    ]


def _require_no_closing_brace(text: str, filename: str) -> None:
    if "}" in text:
        raise PermanentError(f"{filename}: malformed brace group in pattern")


def _group_end(pattern: str, start: int, filename: str) -> int:
    for index in range(start + 1, len(pattern)):
        if pattern[index] == "{":
            raise PermanentError(f"{filename}: nested brace groups are not supported: {pattern!r}")
        if pattern[index] == "}":
            return index
    raise PermanentError(f"{filename}: unterminated brace group in pattern {pattern!r}")


def select_directories(patterns: Iterable[str], directories: Iterable[str]) -> list[str]:
    """Diretórios que casam com algum padrão positivo e com nenhum negado.

    Diretórios dentro de ``node_modules`` nunca entram.
    """
    included, excluded = _split_patterns(patterns)
    return [
        directory
        for directory in directories
        if _NODE_MODULES not in directory.split("/")
        and _matches_any(included, directory)
        and not _matches_any(excluded, directory)
    ]


def _split_patterns(patterns: Iterable[str]) -> tuple[list[_Segments], list[_Segments]]:
    included: list[_Segments] = []
    excluded: list[_Segments] = []
    for pattern in patterns:
        negated = pattern.startswith(_NEGATION)
        segments = _pattern_segments(pattern.removeprefix(_NEGATION))
        (excluded if negated else included).append(segments)
    return included, excluded


def _pattern_segments(pattern: str) -> _Segments:
    normalized = posixpath.normpath(pattern.strip())
    return tuple(segment for segment in normalized.split("/") if segment)


def _matches_any(patterns: Iterable[_Segments], directory: str) -> bool:
    segments = tuple(directory.split("/"))
    return any(_segments_match(pattern, segments) for pattern in patterns)


def _segments_match(pattern: _Segments, path: _Segments) -> bool:
    if not pattern:
        return not path
    head, rest = pattern[0], pattern[1:]
    if head == _RECURSIVE:
        skippable = _leading_visible(path)
        return any(_segments_match(rest, path[skipped:]) for skipped in range(skippable + 1))
    return bool(path) and _segment_matches(head, path[0]) and _segments_match(rest, path[1:])


def _leading_visible(path: _Segments) -> int:
    count = 0
    for segment in path:
        if segment.startswith(_DOT):
            break
        count += 1
    return count


def _segment_matches(pattern: str, segment: str) -> bool:
    if segment.startswith(_DOT) and not pattern.startswith(_DOT):
        return False
    return fnmatchcase(segment, pattern)
