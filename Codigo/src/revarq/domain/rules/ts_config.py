"""Opções de resolução (``baseUrl`` e ``paths``) do ``tsconfig.json`` mais próximo de um arquivo.

Trabalha só sobre o conteúdo dos arquivos de configuração (``caminho -> texto``). Segue
``extends`` relativo (com ou sem ``.json``, texto ou lista); ``extends`` para pacote npm é
ignorado. ``baseUrl`` e ``paths`` vêm da primeira configuração da cadeia que os declara
(o filho vence o pai, e ``paths`` do filho substitui o do pai por inteiro).
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from revarq.domain.rules.jsonc import parse_jsonc
from revarq.domain.rules.ts_source_files import join_path, parent_directories

__all__ = ["CompilerOptions", "TsConfigs"]

_NAMES = ("tsconfig.json", "jsconfig.json")
_MAX_EXTENDS_DEPTH = 16


@dataclass(frozen=True, slots=True)
class CompilerOptions:
    """``base_url``: pasta absoluta (relativa à raiz do repositório) ou ``None``.

    ``paths``: padrão → alvos; ``paths_base`` é a pasta contra a qual os alvos valem
    (o ``baseUrl`` se houver, senão a pasta da configuração que declarou ``paths``).
    """

    base_url: str | None = None
    paths: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    paths_base: str = ""


class TsConfigs:
    def __init__(self, files: Collection[str], configs: Mapping[str, str]) -> None:
        self._files = frozenset(files)
        self._configs = {path: text for path, text in configs.items() if path in self._files}
        self._cache: dict[str, CompilerOptions] = {}

    def options_for(self, source: str) -> CompilerOptions | None:
        """Opções da configuração mais próxima de ``source``; ``None`` se não há nenhuma."""
        config = self._nearest(source)
        if config is None:
            return None
        if config not in self._cache:
            self._cache[config] = self._options(config)
        return self._cache[config]

    def _nearest(self, source: str) -> str | None:
        for directory in parent_directories(source):
            for name in _NAMES:
                path = f"{directory}/{name}" if directory else name
                if path in self._configs:
                    return path
        return None

    def _options(self, config: str) -> CompilerOptions:
        chain = self._chain(config)
        base_url: str | None = None
        paths: Mapping[str, tuple[str, ...]] | None = None
        paths_dir = ""
        for path, document in chain:
            directory = _directory(path)
            options = document.get("compilerOptions")
            if not isinstance(options, dict):
                continue
            if base_url is None and isinstance(options.get("baseUrl"), str):
                base_url = join_path(directory, options["baseUrl"])
            if paths is None and isinstance(options.get("paths"), dict):
                paths = _paths(options["paths"])
                paths_dir = directory
        return CompilerOptions(
            base_url=base_url,
            paths=paths or {},
            paths_base=base_url if base_url is not None else paths_dir,
        )

    def _chain(self, config: str) -> list[tuple[str, dict[str, object]]]:
        """A configuração e seus ``extends`` em ordem de precedência (o filho primeiro)."""
        chain: list[tuple[str, dict[str, object]]] = []
        seen: set[str] = set()
        pending = [config]
        while pending and len(chain) < _MAX_EXTENDS_DEPTH:
            path = pending.pop(0)
            if path in seen or path not in self._configs:
                continue
            seen.add(path)
            document = parse_jsonc(self._configs[path])
            if not isinstance(document, dict):
                continue
            chain.append((path, document))
            pending[:0] = self._parents(path, document.get("extends"))
        return chain

    def _parents(self, path: str, extends: object) -> list[str]:
        names = extends if isinstance(extends, list) else [extends]
        found: list[str] = []
        for name in reversed(names):  # com lista, o último da lista tem precedência
            resolved = self._parent(path, name)
            if resolved is not None:
                found.append(resolved)
        return found

    def _parent(self, path: str, name: object) -> str | None:
        if not isinstance(name, str) or not name.startswith("."):
            return None
        target = join_path(_directory(path), name)
        if target is None:
            return None
        for candidate in (target, f"{target}.json", f"{target}/tsconfig.json"):
            if candidate in self._configs:
                return candidate
        return None


def _directory(path: str) -> str:
    return path.rpartition("/")[0]


def _paths(raw: Mapping[str, object]) -> dict[str, tuple[str, ...]]:
    return {
        pattern: tuple(target for target in targets if isinstance(target, str))
        for pattern, targets in raw.items()
        if isinstance(targets, list)
    }
