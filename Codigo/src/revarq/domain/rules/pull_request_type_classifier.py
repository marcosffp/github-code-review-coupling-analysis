"""Classifica o PR pelo título e, na falta de correspondência, pelas labels."""

import re
from collections.abc import Sequence

from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.rules.pull_request_type_table import PullRequestTypeTable

__all__ = ["PullRequestTypeClassifier"]

_TITLE_DELIMITERS = (":", "(", "!", "]", " ", "/")
_LABEL_SCOPE_SEPARATORS = re.compile(r"[:/]")
_OPTIONAL_OPENING = "["


class PullRequestTypeClassifier:
    """Classifica pelo prefixo do título e, depois, pelas labels.

    Falsos positivos em frases comuns (por exemplo, "fix the build") são
    aceitos, conforme a decisão D5.
    """

    def __init__(self, table: PullRequestTypeTable) -> None:
        self._table = table

    def classify(self, title: str, labels: Sequence[str]) -> PullRequestType:
        return (
            self._type_from_title(title) or self._type_from_labels(labels) or PullRequestType.OTHER
        )

    def _type_from_title(self, title: str) -> PullRequestType | None:
        head = title.strip().removeprefix(_OPTIONAL_OPENING).lower()
        for pr_type in PullRequestType:
            prefixes = self._table.title_prefixes.get(pr_type, ())
            if any(_starts_with_term(head, prefix) for prefix in prefixes):
                return pr_type
        return None

    def _type_from_labels(self, labels: Sequence[str]) -> PullRequestType | None:
        lowered = {_normalized_label(label) for label in labels}
        for pr_type in PullRequestType:
            if lowered.intersection(self._table.labels.get(pr_type, ())):
                return pr_type
        return None


def _starts_with_term(head: str, term: str) -> bool:
    rest = head.removeprefix(term)
    return rest != head and (not rest or rest.startswith(_TITLE_DELIMITERS))


def _normalized_label(label: str) -> str:
    return _LABEL_SCOPE_SEPARATORS.split(label.lower().strip())[-1].strip()
