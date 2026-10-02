"""Leitor mínimo do ``pnpm-workspace.yaml``: só a lista ``packages:`` de nível superior."""

import re
from collections.abc import Iterable

from revarq.domain.errors import PermanentError

__all__ = ["PNPM_FILE", "pnpm_patterns"]

PNPM_FILE = "pnpm-workspace.yaml"

_HEAD = re.compile(r"^packages\s*:(?P<rest>.*)$")
_ITEM = re.compile(r"^\s*-(?:\s+(?P<value>.*))?$")
_QUOTES = frozenset({"'", '"'})


def pnpm_patterns(text: str) -> list[str]:
    """Padrões da lista ``packages:`` em bloco ou em linha única; sem a chave, vazio."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        head = _HEAD.match(line)
        if head:
            return _from_head(head.group("rest").strip(), lines[index + 1 :])
    return []


def _from_head(rest: str, following: Iterable[str]) -> list[str]:
    if not rest or rest.startswith("#"):
        return [_block_item(line) for line in _block(following)]
    if rest.startswith("["):
        return _flow_items(rest[1:])
    raise PermanentError(f"{PNPM_FILE}: unsupported 'packages:' value {rest!r}")


def _block(lines: Iterable[str]) -> Iterable[str]:
    for line in lines:
        if _is_blank_or_comment(line):
            continue
        if not _ITEM.match(line):
            return
        yield line


def _is_blank_or_comment(line: str) -> bool:
    stripped = line.strip()
    return not stripped or stripped.startswith("#")


def _block_item(line: str) -> str:
    match = _ITEM.match(line)
    value = ((match.group("value") if match else None) or "").strip()
    if value.startswith("#"):
        value = ""
    elif value[:1] not in _QUOTES:
        value = value.split(" #", 1)[0].strip()
    return _scalar(value, line)


def _scalar(value: str, context: str) -> str:
    if not value:
        raise PermanentError(f"{PNPM_FILE}: empty workspace pattern in {context!r}")
    if value[0] in _QUOTES:
        return _quoted_value(value)
    return value


def _quoted_value(value: str) -> str:
    quote = value[0]
    end = value.find(quote, 1)
    rest = value[end + 1 :].strip() if end != -1 else "?"
    if end == -1 or (rest and not rest.startswith("#")):
        raise PermanentError(f"{PNPM_FILE}: malformed workspace pattern {value!r}")
    return value[1:end]


def _flow_items(body: str) -> list[str]:
    raw = [item.strip() for item in _split_flow(body)]
    if raw == [""]:
        return []
    if len(raw) > 1 and raw[-1] == "":
        raw.pop()
    return [_scalar(item, body) for item in raw]


def _split_flow(body: str) -> list[str]:
    items: list[str] = []
    current: list[str] = []
    quote = ""
    for index, char in enumerate(body):
        if quote:
            quote = "" if char == quote else quote
        elif char in _QUOTES:
            quote = char
        elif char in ",]":
            items.append("".join(current))
            current = []
            if char == "]":
                _require_only_comment(body[index + 1 :])
                return items
            continue
        current.append(char)
    raise PermanentError(f"{PNPM_FILE}: unterminated flow sequence in 'packages:'")


def _require_only_comment(tail: str) -> None:
    stripped = tail.strip()
    if stripped and not stripped.startswith("#"):
        raise PermanentError(f"{PNPM_FILE}: unexpected text after flow sequence: {stripped!r}")
