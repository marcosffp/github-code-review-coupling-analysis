"""Versões do Node aceitas pelo dependency-cruiser (campo ``engines`` do pacote)."""

import re
from dataclasses import dataclass
from typing import Final

from revarq.domain.errors import ConfigurationError

__all__ = [
    "DEPENDENCY_CRUISER_NODE_RANGES",
    "NodeRange",
    "node_major",
    "supported_node_range",
]

_NODE_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


@dataclass(frozen=True, slots=True)
class NodeRange:
    """União de faixas de versão maior do Node, como em ``^22 || ^24 || >=26``."""

    spec: str
    majors: frozenset[int] = frozenset()
    minimum_open: int | None = None

    def accepts(self, major: int) -> bool:
        return major in self.majors or (
            self.minimum_open is not None and major >= self.minimum_open
        )


# Pacote -> intervalo de ``engines.node`` conferido no pacote publicado.
DEPENDENCY_CRUISER_NODE_RANGES: Final[dict[str, NodeRange]] = {
    "18.5.0": NodeRange("^22 || ^24 || >=26", frozenset({22, 24}), 26),
}


def supported_node_range(dependency_cruiser_version: str) -> NodeRange | None:
    """Intervalo conhecido para a versão fixada, ou ``None`` se ela não foi conferida."""
    return DEPENDENCY_CRUISER_NODE_RANGES.get(dependency_cruiser_version)


def node_major(version: str) -> int:
    """Versão maior de uma saída como ``v25.6.1``."""
    match = _NODE_VERSION.match(version.strip())
    if match is None:
        raise ConfigurationError(f"unrecognised node version: {version!r}")
    return int(match.group(1))
