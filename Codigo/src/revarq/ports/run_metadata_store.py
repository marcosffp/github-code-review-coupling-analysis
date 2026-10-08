"""Portas dos metadados de execução: onde ficam e de onde vêm o código e as ferramentas."""

from typing import Protocol

from revarq.domain.models.run_metadata import RunEnvironment, RunMetadata

__all__ = ["RunEnvironmentProbe", "RunMetadataStore"]


class RunMetadataStore(Protocol):
    def record(self, metadata: RunMetadata) -> None:
        """Grava os metadados; a execução da etapa troca a anterior da mesma etapa.

        As demais etapas já gravadas ficam como estão.
        """
        ...


class RunEnvironmentProbe(Protocol):
    def probe(self) -> RunEnvironment:
        """O hash do código e as versões das ferramentas; o que faltar vira ``desconhecida``."""
        ...
