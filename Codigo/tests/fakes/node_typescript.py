"""Acesso ao ``node`` com TypeScript local (sem rede) para os testes da ferramenta Node."""

import os
import shutil
import subprocess
from pathlib import Path

from revarq.adapters.extractors.ts_import_lister import NodeTsImportLister
from revarq.adapters.runner.subprocess_runner import SubprocessRunner

__all__ = ["SKIP_REASON", "node_lister"]

SKIP_REASON = "node with typescript is not available (set REVARQ_TEST_TYPESCRIPT)"
_TIMEOUT = 60.0


def _exposes_the_js_api(package: Path) -> bool:
    """O pacote precisa ter ``preProcessFile``: o TypeScript nativo (7+) não tem a API em JS."""
    check = (
        "const ts=require(process.argv[1]);process.exit(typeof ts.preProcessFile==='function'?0:1)"
    )
    try:
        done = subprocess.run(
            ["node", "-e", check, str(package)], capture_output=True, timeout=30, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def _typescript_package() -> Path | None:
    configured = os.environ.get("REVARQ_TEST_TYPESCRIPT")
    candidates = [Path(configured)] if configured else []
    tsc = shutil.which("tsc")
    if tsc is not None:
        candidates.append(Path(tsc).resolve().parents[1])
    for candidate in candidates:
        if (candidate / "package.json").is_file() and _exposes_the_js_api(candidate):
            return candidate
    return None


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
