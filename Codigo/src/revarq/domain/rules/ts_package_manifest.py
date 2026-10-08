"""Leitura do ``package.json``: nome, campos de entrada e os mapas ``exports`` e ``imports``.

Os mapas seguem a resolução do Node: chave exata ou padrão com um ``*`` (vence o de maior
prefixo), alvo texto, lista (o primeiro que resolve) ou condições. Das condições valem as
de ``ACTIVE_CONDITIONS``, na ordem em que aparecem no objeto.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from revarq.domain.rules.jsonc import parse_jsonc

__all__ = ["ACTIVE_CONDITIONS", "Manifest", "match_entry", "parse_manifest", "targets"]

ACTIVE_CONDITIONS = frozenset(
    {"types", "import", "require", "node", "module", "default", "source", "typescript"}
)
_ENTRY_FIELDS = ("source", "types", "typings", "module", "main")
_ROOT = "."


@dataclass(frozen=True, slots=True)
class Manifest:
    directory: str
    name: str | None
    exports: object
    imports: Mapping[str, object] | None
    entries: tuple[str, ...]

    def export_targets(self, subpath: str) -> list[str]:
        """Alvos de ``exports`` para ``.`` ou ``./subcaminho``; vazio se não declarado."""
        mapping = _exports_mapping(self.exports)
        if mapping is None:
            return []
        matched = match_entry(mapping, subpath)
        return [] if matched is None else targets(*matched)

    def import_targets(self, specifier: str) -> list[str] | None:
        """Alvos de ``imports`` para ``#nome``; ``None`` se o ``package.json`` não o declara."""
        if self.imports is None:
            return None
        matched = match_entry(self.imports, specifier)
        return None if matched is None else targets(*matched)


def parse_manifest(directory: str, text: str) -> Manifest | None:
    """O manifesto, ou ``None`` se o texto não é um objeto JSON."""
    document = parse_jsonc(text)
    if not isinstance(document, dict):
        return None
    name = document.get("name")
    imports = document.get("imports")
    return Manifest(
        directory=directory,
        name=name if isinstance(name, str) and name else None,
        exports=document.get("exports"),
        imports=imports if isinstance(imports, dict) else None,
        entries=tuple(
            value for field in _ENTRY_FIELDS if isinstance(value := document.get(field), str)
        ),
    )


def match_entry(mapping: Mapping[str, object], key: str) -> tuple[object, str | None] | None:
    """Valor da chave exata ou do padrão ``prefixo*sufixo`` de maior prefixo e o trecho do ``*``."""
    if key in mapping:
        return mapping[key], None
    best: tuple[int, object, str] | None = None
    for pattern, value in mapping.items():
        prefix, star, suffix = pattern.partition("*")
        fits = (
            star
            and key.startswith(prefix)
            and key.endswith(suffix)
            and len(key) >= len(prefix) + len(suffix)
        )
        if fits and (best is None or len(prefix) > best[0]):
            best = (len(prefix), value, key[len(prefix) : len(key) - len(suffix)])
    return None if best is None else (best[1], best[2])


def targets(value: object, star: str | None) -> list[str]:
    """Alvos em texto de um valor de ``exports``/``imports``, com o ``*`` já substituído."""
    if isinstance(value, str):
        return [value if star is None else value.replace("*", star)]
    if isinstance(value, list):
        return [target for item in value for target in targets(item, star)]
    if isinstance(value, dict):
        return [
            target
            for condition, item in value.items()
            if condition in ACTIVE_CONDITIONS
            for target in targets(item, star)
        ]
    return []


def _exports_mapping(exports: object) -> Mapping[str, object] | None:
    if exports is None:
        return None
    if isinstance(exports, dict) and all(key.startswith(_ROOT) for key in exports):
        return exports
    return {_ROOT: exports}
