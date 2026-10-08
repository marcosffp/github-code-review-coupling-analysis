"""Repositórios git reais em ``tmp_path`` para os testes dos adapters de git."""

import os
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path

__all__ = ["commit_files", "git", "init_repository", "make_partial_clone", "needs_git"]

import pytest

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

_LOCATION_VARIABLES = frozenset(
    {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"}
)
_IDENTITY = {
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def git(cwd: Path, *args: str) -> str:
    """Roda o git em ``cwd`` isolado da configuração do usuário e devolve a saída padrão."""
    env = {k: v for k, v in os.environ.items() if k not in _LOCATION_VARIABLES}
    env.update(_IDENTITY)
    completed = subprocess.run(
        ["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True
    )
    return completed.stdout.strip()


def init_repository(path: Path) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    return path


def commit_files(repo: Path, files: Mapping[str, str | bytes | None], message: str = "c") -> str:
    """Escreve (ou apaga, com ``None``) os arquivos, faz o commit e devolve o SHA."""
    for relative, content in files.items():
        target = repo / relative
        if content is None:
            target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def make_partial_clone(origin: Path, destination: Path, *, allow_any_sha: bool = True) -> Path:
    """Clone parcial (``--filter=blob:none``) de ``origin`` por ``file://``, sem checkout."""
    git(origin, "config", "uploadpack.allowFilter", "true")
    git(origin, "config", "uploadpack.allowAnySHA1InWant", "true" if allow_any_sha else "false")
    git(
        destination.parent,
        "clone",
        "-q",
        "--filter=blob:none",
        "--no-checkout",
        origin.as_uri(),
        destination.name,
    )
    return destination
