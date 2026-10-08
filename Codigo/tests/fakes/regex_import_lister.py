"""Listador de imports por expressão regular, para testar sem Node (cobre as formas dos testes)."""

import re
from collections.abc import Mapping

__all__ = ["RegexImportLister"]

_PATTERNS = (
    re.compile(r"""\bfrom\s+['"]([^'"]+)['"]"""),
    re.compile(r"""\bimport\s+['"]([^'"]+)['"]"""),
    re.compile(r"""\brequire\(\s*['"]([^'"]+)['"]\s*\)"""),
    re.compile(r"""\bimport\(\s*['"`]([^'"`]+)['"`]\s*\)"""),
)


class RegexImportLister:
    def __init__(self) -> None:
        self.calls = 0

    def list_imports(self, texts: Mapping[str, str]) -> Mapping[str, tuple[str, ...]]:
        self.calls += 1
        return {key: _specifiers(text) for key, text in texts.items()}


def _specifiers(text: str) -> tuple[str, ...]:
    found: list[tuple[int, str]] = []
    for pattern in _PATTERNS:
        found.extend((match.start(), match.group(1)) for match in pattern.finditer(text))
    return tuple(dict.fromkeys(spec for _, spec in sorted(found)))
