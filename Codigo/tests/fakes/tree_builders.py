"""Árvores de arquivos reais em ``tmp_path``, planas ou como repositório git."""

import os
import shutil
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path

import pytest

from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.adapters.vcs.git.git_cli_checkout import GitCliCheckout

__all__ = ["git_tree", "needs_git", "plain_tree"]

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

_GIT_TIMEOUT = 60.0


def _content_of(files: Iterable[str] | Mapping[str, str]) -> dict[str, str]:
    if isinstance(files, Mapping):
        return dict(files)
    return dict.fromkeys(files, "")


def plain_tree(root: Path, files: Iterable[str] | Mapping[str, str]) -> tuple[str, ...]:
    """Cria os arquivos em ``root`` (vazios, ou com o conteúdo dado) e devolve os caminhos."""
    content = _content_of(files)
    for relative, text in content.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return tuple(sorted(content))


def git_tree(root: Path, files: Iterable[str] | Mapping[str, str]) -> tuple[str, ...]:
    """Cria os arquivos num repositório git novo e devolve os rastreados, como o pipeline lê."""
    plain_tree(root, files)
    for command in (["init", "--quiet"], ["add", "--all"]):
        subprocess.run(
            ["git", "-C", str(root), *command],
            check=True,
            capture_output=True,
            env={"PATH": os.environ.get("PATH", ""), "HOME": str(root)},
        )
    checkout = GitCliCheckout(SubprocessRunner(), root.parent / "work", "git", _GIT_TIMEOUT)
    return checkout.tracked_files(root)
