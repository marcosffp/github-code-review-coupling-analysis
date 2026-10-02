"""Poda um payload de exemplo para o formato que uma consulta GraphQL realmente seleciona.

Subconjunto de GraphQL suportado:

- campos, com ou sem sub-seleção;
- aliases (``alias: campo``): a chave na resposta é o alias;
- argumentos entre parênteses, que são ignorados;
- fragmentos inline (``... on Tipo { ... }``): seus campos só valem para um objeto cujo
  ``__typename`` seja ``Tipo``. Campos fora de fragmentos valem sempre.

Não suportados, e rejeitados com ``ValueError``: fragmentos nomeados (``...Nome``),
diretivas (``@include``, ``@skip``) e vírgulas entre campos.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

__all__ = ["Shape", "prune_to_selection", "selection_shape"]

_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|\.\.\.|[{}():]|[^\s{}():"]+')
_TYPENAME = "__typename"


@dataclass
class Shape:
    fields: dict[str, "Shape"] = field(default_factory=dict)
    fragments: list[tuple[str, "Shape"]] = field(default_factory=list)

    @property
    def is_leaf(self) -> bool:
        return not self.fields and not self.fragments


def selection_shape(query: str, *path: str) -> Shape:
    """Árvore de campos (pela chave da resposta, isto é, o alias) sob ``path`` na consulta."""
    tokens = _TOKEN.findall(query)
    shape, _ = _parse_selection(tokens, _first_brace(tokens) + 1)
    for key in path:
        shape = shape.fields[key]
    return shape


def prune_to_selection(value: object, shape: Shape) -> object:
    """Mantém do ``value`` só o que ``shape`` seleciona; folhas ficam inteiras."""
    return _prune(value, [shape])


def _prune(value: object, shapes: list[Shape]) -> object:
    if value is None or all(shape.is_leaf for shape in shapes):
        return value
    if isinstance(value, list):
        return [_prune(item, shapes) for item in value]
    if isinstance(value, Mapping):
        return _prune_object(value, shapes)
    return value


def _prune_object(value: Mapping[str, object], shapes: list[Shape]) -> dict[str, object]:
    typename = value.get(_TYPENAME)
    groups: dict[str, list[Shape]] = {}
    for shape in _active(shapes, typename):
        for key, sub in shape.fields.items():
            groups.setdefault(key, []).append(sub)
    return {key: _prune(value[key], subs) for key, subs in groups.items() if key in value}


def _active(shapes: list[Shape], typename: object) -> list[Shape]:
    active: list[Shape] = []
    for shape in shapes:
        active.append(shape)
        matching = [sub for condition, sub in shape.fragments if condition == typename]
        active.extend(_active(matching, typename))
    return active


def _skip_parens(tokens: list[str], pos: int) -> int:
    depth = 0
    while True:
        depth += {"(": 1, ")": -1}.get(tokens[pos], 0)
        pos += 1
        if depth == 0:
            return pos


def _first_brace(tokens: list[str]) -> int:
    pos = 0
    while tokens[pos] != "{":
        pos = _skip_parens(tokens, pos) if tokens[pos] == "(" else pos + 1
    return pos


def _merge(target: Shape, extra: Shape) -> None:
    for key, sub in extra.fields.items():
        _merge(target.fields.setdefault(key, Shape()), sub)
    target.fragments.extend(extra.fragments)


def _parse_selection(tokens: list[str], pos: int) -> tuple[Shape, int]:
    shape = Shape()
    while tokens[pos] != "}":
        if tokens[pos] == "...":
            pos = _parse_inline_fragment(tokens, pos, shape)
        else:
            pos = _parse_field(tokens, pos, shape)
    return shape, pos + 1


def _parse_inline_fragment(tokens: list[str], pos: int, shape: Shape) -> int:
    if tokens[pos + 1] != "on":
        raise ValueError(f"named fragment spreads are not supported: ...{tokens[pos + 1]}")
    condition = tokens[pos + 2]
    _reject_directive(tokens[pos + 3])
    sub, end = _parse_selection(tokens, pos + 4)
    shape.fragments.append((condition, sub))
    return end


def _parse_field(tokens: list[str], pos: int, shape: Shape) -> int:
    key = tokens[pos]
    _reject_unsupported_name(key)
    pos += 1
    if tokens[pos] == ":":
        pos += 2
    if tokens[pos] == "(":
        pos = _skip_parens(tokens, pos)
    _reject_directive(tokens[pos])
    sub = Shape()
    if tokens[pos] == "{":
        sub, pos = _parse_selection(tokens, pos + 1)
    _merge(shape.fields.setdefault(key, Shape()), sub)
    return pos


def _reject_directive(token: str) -> None:
    if token.startswith("@"):
        raise ValueError(f"directives are not supported: {token}")


def _reject_unsupported_name(token: str) -> None:
    _reject_directive(token)
    if "," in token:
        raise ValueError(f"commas between fields are not supported: {token!r}")
