"""Dependência de um arquivo para outro, como sai de um extrator."""

from dataclasses import dataclass

from revarq.domain.models.invariants import require_relative_path

__all__ = ["FileEdge"]


@dataclass(frozen=True, slots=True, order=True)
class FileEdge:
    source: str
    target: str

    def __post_init__(self) -> None:
        require_relative_path(self.source, "source")
        require_relative_path(self.target, "target")
