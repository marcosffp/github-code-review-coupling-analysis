"""Lista os imports de arquivos TypeScript/JavaScript com a ferramenta Node ``ts_imports``.

A ferramenta (``tools/ts_imports/ts_imports.js``) só lê o texto e devolve, por arquivo, os
especificadores de import; a resolução para arquivos é feita em Python. Roda no mesmo
esquema do dependency-cruiser: ``npx --yes -p typescript@<versão fixa> -- node <script>``,
com a mesma versão de ``[extractors] typescript_version``.
"""

import json
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

from revarq.adapters.extractors.npx_prefix import npx_prefix
from revarq.domain.errors import PermanentError
from revarq.ports.command_runner import CommandRunner

__all__ = [
    "DEFAULT_SCRIPT",
    "ImportLister",
    "NodeTsImportLister",
    "npx_node_command",
    "parse_tool_output",
]

# Codigo/src/revarq/adapters/extractors/ts_import_lister.py -> Codigo/tools/ts_imports/
DEFAULT_SCRIPT = Path(__file__).resolve().parents[4] / "tools" / "ts_imports" / "ts_imports.js"


class ImportLister(Protocol):
    def list_imports(self, texts: Mapping[str, str]) -> Mapping[str, tuple[str, ...]]:
        """Especificadores de import de cada texto, na ordem do código e sem repetição."""
        ...


def npx_node_command(npx: str, typescript_version: str) -> list[str]:
    """Prefixo do comando: ``node`` com o TypeScript fixado, como o dependency-cruiser."""
    return [
        npx,
        "--yes",
        "--prefix",
        npx_prefix(),
        "-p",
        f"typescript@{typescript_version}",
        "--",
        "node",
    ]


class NodeTsImportLister:
    def __init__(
        self,
        runner: CommandRunner,
        command: Sequence[str],
        timeout_seconds: float,
        *,
        script: Path = DEFAULT_SCRIPT,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self._runner = runner
        self._command = list(command)
        self._script = script
        self._timeout_seconds = timeout_seconds
        self._env = env
        self.typescript_version: str | None = None

    def list_imports(self, texts: Mapping[str, str]) -> Mapping[str, tuple[str, ...]]:
        if not texts:
            return {}
        # Pasta temporária fora do repositório: o código analisado nunca é executado.
        with tempfile.TemporaryDirectory(prefix="revarq-ts-imports-") as directory:
            entry = Path(directory) / "input.json"
            files = [{"id": key, "text": text} for key, text in sorted(texts.items())]
            entry.write_text(json.dumps({"files": files}), encoding="utf-8")
            result = self._runner.run(
                [*self._command, str(self._script), str(entry)],
                Path(directory),
                self._timeout_seconds,
                self._env,
            )
        version, imports = parse_tool_output(result.stdout, set(texts))
        self.typescript_version = version
        return imports


def parse_tool_output(stdout: str, expected: set[str]) -> tuple[str, dict[str, tuple[str, ...]]]:
    """Versão do TypeScript e imports por chave; saída inválida levanta ``PermanentError``."""
    try:
        document = json.loads(stdout)
    except ValueError as error:
        raise PermanentError(f"invalid ts_imports output: {error}") from error
    if not isinstance(document, dict):
        raise PermanentError("invalid ts_imports output: top level is not an object")
    version = document.get("typescript_version")
    raw = document.get("imports")
    if not isinstance(version, str) or not isinstance(raw, dict):
        raise PermanentError("invalid ts_imports output: missing 'typescript_version' or 'imports'")
    imports = {key: _specifiers(key, value) for key, value in raw.items()}
    missing = expected - set(imports)
    if missing:
        raise PermanentError(f"invalid ts_imports output: no result for {sorted(missing)[:3]}")
    return version, imports


def _specifiers(key: str, value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise PermanentError(f"invalid ts_imports output: bad imports for {key!r}")
    return tuple(value)
