"""C2: o repositório é um projeto de software, não uma lista, curso ou espelho.

As palavras excluídas valem de forma diferente conforme o texto. Nome e topics são curtos e
deliberados, então qualquer token da lista (ou o token sem o ``s`` final) reprova, e o par
adjacente ``cheat sheet`` também. A descrição é texto livre e produziria falsos reprovados
com palavras soltas ("mailing list", "of course"); nela só valem as frases de
``_DESCRIPTION_PHRASES``, como palavras inteiras e sem diferenciar maiúsculas.
"""

import re
from collections.abc import Iterable
from itertools import pairwise

from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.models.repository_metadata import RepositoryMetadata

__all__ = ["SoftwareProjectCriterion"]

_EXCLUDED_WORDS = frozenset(
    {
        "awesome",
        "tutorial",
        "tutorials",
        "course",
        "curated",
        "list",
        "interview",
        "cheatsheet",
        "examples",
    }
)
_CHEAT_SHEET = ("cheat", "sheet")
_DESCRIPTION_PHRASES = (
    "awesome list",
    "curated list",
    "list of",
    "tutorial",
    "tutorials",
    "course",
    "courses",
    "cheat sheet",
    "cheatsheet",
    "interview questions",
    "examples for",
    "learning resources",
)
_WORD = re.compile(r"[^\W_]+")
# "of course" é locução comum, não um curso.
_OF_COURSE_GUARD = r"(?<!\bof )"
_PHRASE = re.compile(
    r"(?<![^\W_])(?:"
    + "|".join(
        (_OF_COURSE_GUARD if p == "course" else "") + re.escape(p) for p in _DESCRIPTION_PHRASES
    )
    + r")(?![^\W_])"
)


class SoftwareProjectCriterion:
    code: str = "C2"

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        reasons = _failure_reasons(evidence.metadata())
        if reasons:
            return CriterionResult(self.code, False, "; ".join(reasons))
        return CriterionResult(self.code, True, "software project")


def _failure_reasons(metadata: RepositoryMetadata) -> list[str]:
    reasons = [flag for flag, value in _flags(metadata) if value]
    if not metadata.has_build_manifest:
        reasons.append("no build manifest")
    reasons.extend(f"excluded word {word!r}" for word in _excluded_tokens(metadata))
    reasons.extend(f"excluded phrase {phrase!r}" for phrase in _excluded_phrases(metadata))
    return reasons


def _flags(metadata: RepositoryMetadata) -> tuple[tuple[str, bool], ...]:
    return (
        ("is_fork", metadata.is_fork),
        ("is_archived", metadata.is_archived),
        ("is_mirror", metadata.is_mirror),
    )


def _excluded_tokens(metadata: RepositoryMetadata) -> list[str]:
    found: set[str] = set()
    for text in (metadata.repo_id.name, *metadata.topics):
        found.update(_excluded_in_tokens(_WORD.findall(text.lower())))
    return sorted(found)


def _excluded_in_tokens(tokens: list[str]) -> Iterable[str]:
    for token in tokens:
        for candidate in (token, token.removesuffix("s")):
            if candidate in _EXCLUDED_WORDS:
                yield candidate
    for first, second in pairwise(tokens):
        if (first, second) == _CHEAT_SHEET:
            yield " ".join(_CHEAT_SHEET)


def _excluded_phrases(metadata: RepositoryMetadata) -> list[str]:
    text = " ".join(metadata.description.lower().split())
    return sorted(set(_PHRASE.findall(text)))
