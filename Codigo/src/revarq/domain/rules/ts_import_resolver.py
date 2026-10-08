"""Resolução dos imports de TypeScript/JavaScript contra a árvore de arquivos do repositório.

Lógica pura, compartilhada pela extração local ao diff e pela extração por snapshot. Ela não
lê disco nem git: trabalha sobre o conjunto de caminhos rastreados e sobre o **texto** de
poucos arquivos de configuração.

API pública:

- ``config_paths(files)``: quais arquivos de configuração o chamador deve ler do commit
  (todo ``package.json`` fora de ``node_modules`` e todo ``tsconfig*.json``/``jsconfig*.json``).
- ``TsImportResolver(files, configs)``: ``configs`` mapeia caminho -> texto desses arquivos
  (ausentes ou inválidos são ignorados, sem exceção).
- ``resolve(source, specifier)``: o caminho do arquivo alvo (``str``); ``Unresolved`` se o
  especificador não virou arquivo; ``None`` se deve ser ignorado (módulo embutido do Node,
  esquema ``node:``/``data:``/``https:``, ativo que não é código como ``.json`` e ``.css``).
- ``resolve_all(source, specifiers)``: o mesmo para vários, agregado num ``OutEdges``.

Regras, na ordem:

1. Relativo (``./x``, ``../x``, ``.``): extensão omitida, ``.js`` → ``.ts``/``.tsx`` (estilo
   ESM), diretório com ``index``.
2. ``#alias``: campo ``imports`` do ``package.json`` mais próximo (alvos de arquivo ou de
   pacote, condições e padrões com ``*``).
3. Demais, na ordem do ``tsc``: ``paths`` do ``tsconfig`` mais próximo do arquivo (com
   ``extends``; vence o padrão de maior prefixo), depois ``baseUrl``, e por fim pacotes de
   workspace **sem** ``node_modules``: todo ``package.json`` com ``name`` (exceto o da raiz e
   os de ``node_modules``) define um pacote; o nome mais longo vence; a entrada vem de
   ``exports``, ``source``, ``types``, ``module``, ``main`` (com ``dist/`` e ``lib/``
   mapeados para ``src/``) e de ``src/index``/``index``; um subcaminho usa ``exports`` e, na
   falta, ``src/<sub>`` e ``<sub>``.
4. O que sobra é ``Unresolved``: ``workspace`` (casou nome de pacote), ``alias`` (casou
   ``paths``/``imports`` ou tem forma ``@/x``, ``~/x``, ``#x``) ou ``externo``.

Limites conhecidos: só o ``tsconfig.json`` (ou ``jsconfig.json``) mais próximo conta, sem
seguir ``references``; ``extends`` para pacote npm é ignorado; só configs que o chamador leu.
"""

import posixpath
from collections.abc import Collection, Iterable, Mapping

from revarq.domain.models.import_edges import OutEdges, Unresolved, UnresolvedKind
from revarq.domain.rules.ts_config import CompilerOptions, TsConfigs
from revarq.domain.rules.ts_package_manifest import Manifest, match_entry, parse_manifest, targets
from revarq.domain.rules.ts_source_files import SourceFiles, join_path, parent_directories

__all__ = ["TsImportResolver", "config_paths"]

_PACKAGE_JSON = "package.json"
_MAX_DEPTH = 4
_NODE_MODULES = "node_modules"
_CONFIG_STEMS = ("tsconfig", "jsconfig")
_DECLARATION_SUFFIXES = (".d.ts", ".d.mts", ".d.cts")
_ESM_EXTENSIONS = (".js", ".mjs", ".cjs")
_MAPPED_DIRECTORIES = frozenset({"dist", "lib"})
_NODE_BUILTINS = frozenset(
    {
        "assert", "async_hooks", "buffer", "child_process", "cluster", "console", "constants",
        "crypto", "dgram", "diagnostics_channel", "dns", "domain", "events", "fs", "http",
        "http2", "https", "inspector", "module", "net", "os", "path", "perf_hooks", "process",
        "punycode", "querystring", "readline", "repl", "stream", "string_decoder", "sys",
        "timers", "tls", "trace_events", "tty", "url", "util", "v8", "vm", "wasi",
        "worker_threads", "zlib",
    }
)  # fmt: skip
_ALIAS_PREFIXES = ("@/", "~/", "#")


def config_paths(files: Iterable[str]) -> tuple[str, ...]:
    """Arquivos de configuração que o resolvedor usa, ordenados."""
    return tuple(sorted(path for path in files if _is_config(path)))


def _is_config(path: str) -> bool:
    if _NODE_MODULES in path.split("/"):
        return False
    name = posixpath.basename(path)
    if name == _PACKAGE_JSON:
        return True
    return name.endswith(".json") and name.startswith(_CONFIG_STEMS)


class TsImportResolver:
    def __init__(self, files: Collection[str], configs: Mapping[str, str]) -> None:
        self._files = SourceFiles(files)
        self._tsconfigs = TsConfigs(files, configs)
        self._manifests = _manifests(files, configs)
        self._packages = _workspace_packages(self._manifests.values())

    def resolve_all(self, source: str, specifiers: Iterable[str]) -> OutEdges:
        found: set[str] = set()
        unresolved: set[Unresolved] = set()
        for specifier in specifiers:
            result = self.resolve(source, specifier)
            if isinstance(result, str):
                found.add(result)
            elif result is not None:
                unresolved.add(result)
        return OutEdges(source, tuple(found), tuple(unresolved))

    def resolve(self, source: str, specifier: str) -> str | Unresolved | None:
        return self._resolve(source, specifier, 0)

    def _resolve(self, source: str, specifier: str, depth: int) -> str | Unresolved | None:
        spec = specifier.split("?", 1)[0] if not specifier.startswith("#") else specifier
        if not spec or _is_ignored(spec):
            return None
        if spec.startswith("."):
            return self._relative(source, spec, specifier)
        if spec.startswith("#"):
            return self._hash_import(source, spec, depth)
        return self._bare(source, spec, depth)

    def _relative(self, source: str, spec: str, original: str) -> str | Unresolved | None:
        base = join_path(posixpath.dirname(source), spec)
        if base is not None:
            found = self._files.resolve(base)
            if found is not None:
                return found
            if self._files.is_asset(base):
                return None
        return Unresolved(UnresolvedKind.EXTERNAL, original)

    def _bare(self, source: str, spec: str, depth: int) -> str | Unresolved:
        options = self._tsconfigs.options_for(source)
        matched = False
        if options is not None:
            found, matched = self._with_paths(options, spec)
            if found is not None:
                return found
        workspace = self._workspace(spec)
        if workspace is not None:
            return workspace
        if matched or spec == "~" or spec.startswith(_ALIAS_PREFIXES):
            return Unresolved(UnresolvedKind.ALIAS, spec)
        return Unresolved(UnresolvedKind.EXTERNAL, spec)

    def _with_paths(self, options: CompilerOptions, spec: str) -> tuple[str | None, bool]:
        """Alvo por ``paths`` ou ``baseUrl`` e se algum padrão de ``paths`` casou."""
        entry = match_entry(options.paths, spec) if options.paths else None
        if entry is not None:
            values, star = entry
            for target in targets(list(values) if isinstance(values, tuple) else values, star):
                found = self._in_directory(options.paths_base, target)
                if found is not None:
                    return found, True
        if options.base_url is not None:
            found = self._in_directory(options.base_url, spec)
            if found is not None:
                return found, entry is not None
        return None, entry is not None

    def _in_directory(self, directory: str, relative: str) -> str | None:
        base = join_path(directory, relative)
        return None if base is None else self._files.resolve(base)

    def _hash_import(self, source: str, spec: str, depth: int) -> str | Unresolved:
        alias = Unresolved(UnresolvedKind.ALIAS, spec)
        manifest = self._nearest_manifest(source)
        declared = None if manifest is None else manifest.import_targets(spec)
        if manifest is None or declared is None:
            return alias
        for target in declared:
            found = self._import_target(manifest, source, target, depth)
            if found is not None:
                return found
        return alias

    def _import_target(
        self, manifest: Manifest, source: str, target: str, depth: int
    ) -> str | None:
        if target.startswith("."):
            return self._declared_in(manifest.directory, target)
        if depth >= _MAX_DEPTH:
            return None
        result = self._resolve(source, target, depth + 1)
        return result if isinstance(result, str) else None

    def _nearest_manifest(self, source: str) -> Manifest | None:
        for directory in parent_directories(source):
            manifest = self._manifests.get(directory)
            if manifest is not None:
                return manifest
        return None

    def _workspace(self, spec: str) -> str | Unresolved | None:
        for package in self._packages:
            name = package.name or ""
            if spec == name:
                subpath = ""
            elif spec.startswith(f"{name}/"):
                subpath = spec.removeprefix(f"{name}/")
            else:
                continue
            found = self._entry(package) if not subpath else self._subpath(package, subpath)
            return found if found is not None else Unresolved(UnresolvedKind.WORKSPACE, spec)
        return None

    def _entry(self, package: Manifest) -> str | None:
        declared = [*package.export_targets("."), *package.entries]
        for target in declared:
            found = self._declared_in(package.directory, target)
            if found is not None:
                return found
        return self._first_existing(package.directory, ("src/index", "index"))

    def _subpath(self, package: Manifest, subpath: str) -> str | None:
        for target in package.export_targets(f"./{subpath}"):
            found = self._declared_in(package.directory, target)
            if found is not None:
                return found
        plain = _without_esm_extension(subpath)
        return self._first_existing(package.directory, (f"src/{plain}", plain))

    def _first_existing(self, directory: str, relatives: Iterable[str]) -> str | None:
        for relative in relatives:
            found = self._in_directory(directory, relative)
            if found is not None:
                return found
        return None

    def _declared_in(self, directory: str, target: str) -> str | None:
        """Arquivo de código para um alvo declarado em ``exports``/``main``/``imports``."""
        relative = join_path("", target)
        if relative is None:
            return None
        for suffix in _DECLARATION_SUFFIXES:
            relative = relative.removesuffix(suffix) if relative.endswith(suffix) else relative
        for candidate in dict.fromkeys((_mapped_to_src(relative), relative)):
            found = self._in_directory(directory, candidate)
            if found is not None:
                return found
        return None


def _manifests(files: Collection[str], configs: Mapping[str, str]) -> dict[str, Manifest]:
    found: dict[str, Manifest] = {}
    tracked = frozenset(files)
    for path, text in configs.items():
        if path not in tracked or posixpath.basename(path) != _PACKAGE_JSON:
            continue
        if _NODE_MODULES in path.split("/"):
            continue
        directory = posixpath.dirname(path)
        manifest = parse_manifest(directory, text)
        if manifest is not None:
            found[directory] = manifest
    return found


def _workspace_packages(manifests: Iterable[Manifest]) -> tuple[Manifest, ...]:
    named = [manifest for manifest in manifests if manifest.name and manifest.directory]
    return tuple(sorted(named, key=lambda m: (-len(m.name or ""), m.directory)))


def _is_ignored(spec: str) -> bool:
    if ":" in spec.split("/", 1)[0]:
        return True
    root = spec.split("/", 1)[0]
    return root in _NODE_BUILTINS


def _without_esm_extension(subpath: str) -> str:
    for extension in _ESM_EXTENSIONS:
        if subpath.endswith(extension) and len(subpath) > len(extension):
            return subpath.removesuffix(extension)
    return subpath


def _mapped_to_src(relative: str) -> str:
    """``dist/x`` e ``lib/x`` (saída de build) apontam para a fonte ``src/x``."""
    first, separator, rest = relative.partition("/")
    return f"src/{rest}" if separator and first in _MAPPED_DIRECTORIES else relative
