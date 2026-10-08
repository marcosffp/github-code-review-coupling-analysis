"""Leitura tolerante de JSON com comentários e vírgulas finais (o formato do ``tsconfig.json``)."""

import json

__all__ = ["parse_jsonc"]

_BOM = chr(0xFEFF)


def parse_jsonc(text: str) -> object | None:
    """Valor do documento ou ``None`` se, mesmo sem comentários e vírgulas finais, não for JSON."""
    cleaned = _without_trailing_commas(_without_comments(text.lstrip(_BOM)))
    try:
        document: object = json.loads(cleaned)
    except ValueError:
        return None
    return document


def _without_comments(text: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(text):
        index = _copy_next(text, index, out)
    return "".join(out)


def _copy_next(text: str, index: int, out: list[str]) -> int:
    char = text[index]
    pair = text[index : index + 2]
    if char == '"':
        end = _string_end(text, index)
        out.append(text[index:end])
        return end
    if pair == "//":
        newline = text.find("\n", index)
        return len(text) if newline < 0 else newline
    if pair == "/*":
        close = text.find("*/", index + 2)
        return len(text) if close < 0 else close + 2
    out.append(char)
    return index + 1


def _string_end(text: str, start: int) -> int:
    index = start + 1
    while index < len(text):
        if text[index] == "\\":
            index += 2
            continue
        if text[index] == '"':
            return index + 1
        index += 1
    return len(text)


def _without_trailing_commas(text: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == '"':
            end = _string_end(text, index)
            out.append(text[index:end])
            index = end
            continue
        if char == "," and _closes_next(text, index + 1):
            index += 1
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _closes_next(text: str, index: int) -> bool:
    while index < len(text) and text[index] in " \t\r\n":
        index += 1
    return index < len(text) and text[index] in "]}"
