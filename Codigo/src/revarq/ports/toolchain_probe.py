"""Porta de leitura das versões das ferramentas externas, para a verificação prévia."""

from typing import Protocol

__all__ = ["ToolchainProbe"]


class ToolchainProbe(Protocol):
    def node_version(self) -> str | None:
        """Saída de ``node --version`` (por exemplo ``v22.13.0``), ou ``None`` se ausente."""
        ...

    def git_version(self) -> str | None:
        """Saída de ``git --version``, ou ``None`` se o git está ausente."""
        ...
