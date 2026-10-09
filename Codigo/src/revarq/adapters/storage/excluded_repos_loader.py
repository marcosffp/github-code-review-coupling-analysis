"""Lê a lista dos repositórios já usados (``Artefatos/repos_antigos.csv``)."""

import csv
from pathlib import Path

from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.models.repo_id import RepoId

__all__ = ["load_excluded_repos"]

_COLUMN = "repo_id"


def load_excluded_repos(path: Path | None) -> frozenset[RepoId]:
    """Os repositórios da coluna ``repo_id``; sem arquivo configurado, nenhum é excluído."""
    if path is None:
        return frozenset()
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
    except OSError as error:
        raise ConfigurationError(
            f"selection.excluded_repos_file cannot be read: {error}"
        ) from error
    return frozenset(_repo_of(row, path) for row in rows)


def _repo_of(row: dict[str, str], path: Path) -> RepoId:
    value = row.get(_COLUMN)
    if value is None:
        raise ConfigurationError(f"{path}: missing column {_COLUMN!r}")
    try:
        return RepoId.parse(value.strip())
    except ContractViolation as error:
        raise ConfigurationError(f"{path}: {error}") from error
