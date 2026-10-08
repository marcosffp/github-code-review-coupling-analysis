"""Busca de arquivos TypeScript/JavaScript por caminho-base, como o ``tsc`` faz (modo Node).

``SourceFiles.resolve(base)`` tenta, nesta ordem: o próprio arquivo, se a extensão é de
código; ``base`` com a extensão trocada (``.js`` → ``.ts``/``.tsx``, ``.mjs`` → ``.mts``...);
``base`` mais cada extensão de código; e ``base/index`` com cada extensão.
"""

import posixpath
from collections.abc import Collection

__all__ = ["SourceFiles", "join_path", "parent_directories"]

_CODE_EXTENSIONS = (".ts", ".tsx", ".d.ts", ".mts", ".d.mts", ".cts", ".d.cts")
_JS_EXTENSIONS = (".js", ".jsx", ".mjs", ".cjs")
_ALL_CODE = (*_CODE_EXTENSIONS, *_JS_EXTENSIONS)
_FROM_JS = {
    ".js": (".ts", ".tsx", ".d.ts"),
    ".jsx": (".tsx",),
    ".mjs": (".mts", ".d.mts"),
    ".cjs": (".cts", ".d.cts"),
}
_INDEX = tuple(f"index{extension}" for extension in _ALL_CODE)


def join_path(directory: str, relative: str) -> str | None:
    """Caminho normalizado de ``relative`` a partir de ``directory`` ("" é a raiz).

    ``None`` se o resultado sai da raiz do repositório. A raiz em si é ``""``.
    """
    joined = posixpath.normpath(posixpath.join(directory, relative))
    if joined == ".":
        return ""
    if joined == ".." or joined.startswith("../") or joined.startswith("/"):
        return None
    return joined


def parent_directories(path: str) -> list[str]:
    """Pastas que contêm ``path``, da mais próxima à raiz ("" no fim)."""
    directory = posixpath.dirname(path)
    found = [directory]
    while directory:
        directory = posixpath.dirname(directory)
        found.append(directory)
    return found


class SourceFiles:
    def __init__(self, files: Collection[str]) -> None:
        self._files = frozenset(files)

    def contains(self, path: str) -> bool:
        return path in self._files

    def resolve(self, base: str) -> str | None:
        """Arquivo de código para o caminho-base ``base`` (sem ou com extensão), se houver."""
        for candidate in self._candidates(base):
            if candidate in self._files:
                return candidate
        return None

    def is_asset(self, base: str) -> bool:
        """``True`` se ``base`` é um arquivo rastreado que não é código (``.json``, ``.css``)."""
        return base in self._files and not base.endswith(_ALL_CODE)

    def _candidates(self, base: str) -> list[str]:
        candidates: list[str] = []
        stem, extension = _split_js(base)
        if extension is not None:
            candidates.extend(stem + replacement for replacement in _FROM_JS[extension])
        if base.endswith(_ALL_CODE):
            candidates.append(base)
        candidates.extend(base + extension for extension in _ALL_CODE)
        candidates.extend(posixpath.join(base, name) for name in _INDEX)
        return candidates


def _split_js(base: str) -> tuple[str, str | None]:
    for extension in _JS_EXTENSIONS:
        if base.endswith(extension):
            return base.removesuffix(extension), extension
    return base, None
