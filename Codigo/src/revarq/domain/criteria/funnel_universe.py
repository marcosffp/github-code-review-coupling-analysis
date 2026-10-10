"""Critérios de universo do protocolo (5.1): U1 a U6, todos sobre metadados baratos."""

import re

from revarq.domain.criteria._checks import Check, at_least, combine
from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.funnel_evidence import FunnelEvidence
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.models.repository_metadata import RepositoryMetadata

__all__ = [
    "DisjointFromUsedCriterion",
    "NotDerivedCriterion",
    "NotListOrDocsCriterion",
    "OpenLicenseCriterion",
    "PrimaryLanguageShareCriterion",
    "SelfContainedCriterion",
]

_UNOPEN_LICENSES = frozenset({"NOASSERTION", "OTHER"})
_WORD = re.compile(r"[a-z0-9]+")


class PrimaryLanguageShareCriterion:
    """U1: linguagem principal com a parcela mínima do código (em bytes)."""

    code: str = "U1"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._thresholds = thresholds

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        share = evidence.metadata().primary_language_share
        if share is None:
            return combine(self.code, [Check(False, "primary_language_share unknown", "unknown")])
        check = at_least(
            "primary_language_share", round(share, 4), self._thresholds.min_primary_language_share
        )
        return combine(self.code, [check])


class NotDerivedCriterion:
    """U2: nem fork, nem espelho, nem arquivado."""

    code: str = "U2"

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        meta = evidence.metadata()
        flags = {"fork": meta.is_fork, "mirror": meta.is_mirror, "archived": meta.is_archived}
        raised = [name for name, value in flags.items() if value]
        if raised:
            check = Check(False, f"repository is {raised[0]}", raised[0], "none")
            return combine(self.code, [check])
        return combine(self.code, [Check(True, "not a fork, mirror or archived", "none", "none")])


class NotListOrDocsCriterion:
    """U3: nome, tópicos e descrição sem as palavras de lista, documentação, tutorial etc."""

    code: str = "U3"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._words = frozenset(thresholds.excluded_words)

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        found = sorted(self._words & _words_of(evidence.metadata()))
        if found:
            check = Check(False, f"excluded word: {found[0]}", found[0], "none")
            return combine(self.code, [check])
        return combine(self.code, [Check(True, "no excluded word", "none", "none")])


class OpenLicenseCriterion:
    """U4: licença aberta identificada (``spdxId`` presente, nem ``NOASSERTION`` nem ``OTHER``)."""

    code: str = "U4"

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        spdx = evidence.metadata().license_spdx
        if not spdx or spdx.upper() in _UNOPEN_LICENSES:
            check = Check(False, f"license={spdx or 'none'}", spdx or "none", "open")
            return combine(self.code, [check])
        return combine(self.code, [Check(True, f"license={spdx}", spdx, "open")])


class DisjointFromUsedCriterion:
    """U5: fora da lista de repositórios já usados (os 46 do piloto)."""

    code: str = "U5"

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        if evidence.is_excluded():
            check = Check(False, "repository was used before", "used", "unused")
            return combine(self.code, [check])
        return combine(
            self.code, [Check(True, "repository was not used before", "unused", "unused")]
        )


class SelfContainedCriterion:
    """U6: sem submódulos git essenciais nem código vendorizado dominante (aproximação).

    Reprova quando há ``.gitmodules`` e a parcela vendorizada passa do limite.
    """

    code: str = "U6"

    def __init__(self, thresholds: FunnelThresholds) -> None:
        self._limit = thresholds.max_vendored_ratio

    def evaluate(self, evidence: FunnelEvidence) -> CriterionResult:
        meta = evidence.metadata()
        ratio = round(meta.vendored_ratio, 4)
        limit = f"<= {self._limit}"
        if meta.has_gitmodules and ratio > self._limit:
            detail = f"gitmodules with vendored_ratio={ratio} > {self._limit}"
            return combine(self.code, [Check(False, detail, str(ratio), limit)])
        detail = f"gitmodules={meta.has_gitmodules}, vendored_ratio={ratio}"
        return combine(self.code, [Check(True, detail, str(ratio), limit)])


def _words_of(meta: RepositoryMetadata) -> frozenset[str]:
    texts = [meta.repo_id.name, meta.description, *meta.topics]
    return frozenset(word for text in texts for word in _WORD.findall(text.lower()))
