"""Descrição de um arquivo a exportar como CSV, para a etapa de exportação."""

from collections.abc import Callable
from dataclasses import dataclass

__all__ = ["ExportFile"]


@dataclass(frozen=True, slots=True)
class ExportFile:
    """Um arquivo CSV da exportação.

    ``name`` identifica o arquivo (``<esquema>_<sufixo>``), ``schema`` é o nome do esquema (o que
    ``--only`` filtra) e ``write`` grava o arquivo e devolve o número de linhas, ou ``None`` se
    não havia nada a exportar (arquivo opcional e vazio, que então não é criado).
    """

    name: str
    schema: str
    write: Callable[[], int | None]
