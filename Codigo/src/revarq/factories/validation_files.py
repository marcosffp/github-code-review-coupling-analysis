"""Arquivos de texto da validação: o relatório e as justificativas."""

from collections.abc import Callable
from pathlib import Path

from revarq.adapters.storage.csv.atomic_file_writer import AtomicFileWriter
from revarq.application.justifications import parse_justifications
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.repo_id import RepoId

__all__ = ["justifications_reader", "report_writer", "text_writer"]


def report_writer(path: Path) -> Callable[[str], None]:
    """Grava o texto do relatório de forma atômica, sempre por cima do anterior."""
    writer = AtomicFileWriter()

    def write(text: str) -> None:
        writer.write_text(path, text + "\n")

    return write


def text_writer(path: Path) -> Callable[[str], None]:
    """Grava o texto exatamente como veio (sem quebra de linha extra), de forma atômica."""
    writer = AtomicFileWriter()

    def write(text: str) -> None:
        writer.write_text(path, text)

    return write


def justifications_reader(path: Path) -> Callable[[], frozenset[RepoId]]:
    """Lê as justificativas; arquivo ausente é nenhuma justificativa."""

    def read() -> frozenset[RepoId]:
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return frozenset()
        except (OSError, UnicodeDecodeError) as error:
            raise ConfigurationError(f"cannot read {path}: {error}") from error
        return parse_justifications(text)

    return read
