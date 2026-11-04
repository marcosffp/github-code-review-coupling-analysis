"""Registro compartilhado ``integrante,account_id`` com as contas de cada integrante."""

import csv
from pathlib import Path

from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member

__all__ = ["load_account_registry"]


def load_account_registry(path: Path | None) -> dict[str, Member]:
    """Lê o CSV; sem arquivo configurado ou ainda inexistente, o registro está vazio."""
    if path is None or not path.exists():
        return {}
    registry: dict[str, Member] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for line, row in enumerate(csv.reader(handle), start=1):
            if not row or row[0].strip().startswith("#") or row[0].strip() == "integrante":
                continue
            if len(row) != 2:  # noqa: PLR2004 - integrante,account_id
                raise ConfigurationError(f"{path}:{line}: expected 'integrante,account_id'")
            account = row[1].strip()
            member = Member(row[0].strip())
            if registry.setdefault(account, member) != member:
                raise ConfigurationError(
                    f"{path}:{line}: account {account} is listed for two members"
                )
    return registry
