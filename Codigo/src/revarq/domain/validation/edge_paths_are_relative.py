"""Regra 3.9: origem e destino das arestas são caminhos relativos ao repositório."""

import re
from collections.abc import Callable

from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["EdgePathsAreRelative"]

_FILE = "arestas.csv"
_DRIVE_LETTER = re.compile(r"[A-Za-z]:")
_SEPARATORS = re.compile(r"[/\\]")


class EdgePathsAreRelative:
    code = "edge_paths_are_relative"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        violations: list[Violation] = []
        for edge in sorted(dataset.edges, key=_order):
            violations.extend(self._check_edge(edge))
        return violations

    def _check_edge(self, edge: EdgeRecord) -> list[Violation]:
        return [
            Violation(self.code, _FILE, _key(edge, path), f"{side} path {path!r}: {problem}")
            for side, path in (("source", edge.source_file), ("target", edge.target_file))
            if (problem := _problem(path)) is not None
        ]


def _order(edge: EdgeRecord) -> tuple[str, str, str, str]:
    return edge.repo_id.value, edge.commit_sha.value, edge.source_file, edge.target_file


def _key(edge: EdgeRecord, path: str) -> str:
    return f"{edge.repo_id.value}:{edge.commit_sha.value}:{path!r}"


_CHECKS: tuple[tuple[Callable[[str], bool], str], ...] = (
    (lambda path: path.strip() == "", "is blank"),
    (lambda path: path != path.strip(), "has leading or trailing whitespace"),
    (lambda path: path.startswith(("/", "\\")), "starts with a separator"),
    (lambda path: _DRIVE_LETTER.match(path) is not None, "starts with a drive letter"),
    (lambda path: path.startswith("~"), "starts with '~'"),
    (lambda path: "://" in path, "contains a URL scheme"),
    (lambda path: ".." in _SEPARATORS.split(path), "has a '..' segment"),
)


def _problem(path: str) -> str | None:
    return next((message for failed, message in _CHECKS if failed(path)), None)
