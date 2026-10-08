"""Acesso ao ``node`` com TypeScript local (sem rede) para os testes da ferramenta Node."""

import os
import shutil
from pathlib import Path

from revarq.adapters.extractors.ts_import_lister import NodeTsImportLister
from revarq.adapters.runner.subprocess_runner import SubprocessRunner

__all__ = ["SKIP_REASON", "node_lister"]

SKIP_REASON = "node with typescript is not available (set REVARQ_TEST_TYPESCRIPT)"
_TIMEOUT = 60.0


def _typescript_package() -> Path | None:
    configured = os.environ.get("REVARQ_TEST_TYPESCRIPT")
    if configured and (Path(configured) / "package.json").is_file():
        return Path(configured)
    tsc = shutil.which("tsc")
    if tsc is None:
        return None
    candidate = Path(tsc).resolve().parents[1]
    return candidate if (candidate / "package.json").is_file() else None


def node_lister(tmp_path: Path) -> NodeTsImportLister | None:
    """O ``node`` com o TypeScript visível só pelo PATH, como o ``npx -p`` o deixa.

    ``None`` se não houver ``node`` ou um pacote ``typescript`` local (variável
    ``REVARQ_TEST_TYPESCRIPT`` ou o ``tsc`` do PATH): o teste deve então pular.
    """
    package = _typescript_package()
    if shutil.which("node") is None or package is None:
        return None
    modules = tmp_path / "npx" / "node_modules"
    (modules / ".bin").mkdir(parents=True)
    (modules / "typescript").symlink_to(package, target_is_directory=True)
    path = f"{modules / '.bin'}{os.pathsep}{os.environ.get('PATH', '')}"
    return NodeTsImportLister(SubprocessRunner(), ["node"], _TIMEOUT, env={"PATH": path})
