"""Relatório por token: estado, pedidos, cota conhecida, esperas, erros e trabalho (sem o token)."""

import json
import os
import tempfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from revarq.adapters.github.http.token_pool import TokenSnapshot

__all__ = ["render_token_report", "write_token_report_file"]


def _remaining(snapshot: TokenSnapshot) -> str:
    if not snapshot.remaining:
        return "quota unknown"
    return ", ".join(f"{resource}={left}" for resource, left in sorted(snapshot.remaining.items()))


def render_token_report(snapshots: Sequence[TokenSnapshot]) -> str:
    lines = ["tokens:"]
    for item in snapshots:
        until = "" if item.until is None else f" until {item.until:%H:%M:%SZ}"
        why = "" if item.reason is None else f" ({item.reason})"
        errors = ", ".join(f"{kind}={n}" for kind, n in sorted(item.errors.items())) or "none"
        lines.append(
            f"  tk-{item.token_id} [{item.status.value}{until}]{why}: {item.requests} requests, "
            f"{item.units_done} units done, waited {item.waited_seconds:.0f}s, "
            f"left: {_remaining(item)}, errors: {errors}"
        )
    return "\n".join(lines)


def write_token_report_file(path: Path, snapshots: Sequence[TokenSnapshot], now: datetime) -> None:
    """JSON atômico (escreve ao lado e troca), para uma queda não deixar o arquivo pela metade."""
    payload = {
        "written_at": now.isoformat(),
        "tokens": [
            {
                "token_id": item.token_id,
                "account": item.account,
                "status": item.status.value,
                "until": None if item.until is None else item.until.isoformat(),
                "reason": item.reason,
                "requests": item.requests,
                "waited_seconds": round(item.waited_seconds, 1),
                "units_done": item.units_done,
                "errors": dict(item.errors),
                "remaining": dict(item.remaining),
                "resets": {r: moment.isoformat() for r, moment in item.resets.items()},
            }
            for item in snapshots
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
