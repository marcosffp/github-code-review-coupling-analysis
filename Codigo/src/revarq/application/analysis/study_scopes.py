"""Populações, escopos e classes das análises do protocolo."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from revarq.domain.metrics.sensitivity_sets import SensitivitySet, restrict
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord

__all__ = [
    "CLASS_EXPLORATORY",
    "CLASS_PRINCIPAL",
    "MAIN_POPULATION",
    "Population",
    "StudyScope",
    "language_scopes",
    "populations_of",
    "repository_scopes",
]

CLASS_PRINCIPAL: Final = "principal"
CLASS_EXPLORATORY: Final = "exploratoria"
MAIN_POPULATION: Final = "principal"

_LEVEL_GENERAL: Final = "geral"
_LEVEL_LANGUAGE: Final = "linguagem"
_LEVEL_REPOSITORY: Final = "repositorio"


@dataclass(frozen=True, slots=True)
class Population:
    """Um subconjunto nomeado de PRs: a população principal ou uma sensibilidade."""

    label: str
    rows: tuple[PullRequestSarRecord, ...]


@dataclass(frozen=True, slots=True)
class StudyScope:
    """Um recorte de uma população: geral, uma linguagem ou um repositório."""

    level: str
    label: str
    rows: tuple[PullRequestSarRecord, ...]


def populations_of(rows: Iterable[PullRequestSarRecord]) -> tuple[Population, ...]:
    """A população principal seguida dos conjuntos de sensibilidade, em ordem fixa."""
    main = tuple(sorted(rows, key=_order))
    sensitivity = (
        Population(subset.value, tuple(restrict(main, subset))) for subset in SensitivitySet
    )
    return (Population(MAIN_POPULATION, main), *sensitivity)


def language_scopes(rows: Sequence[PullRequestSarRecord]) -> tuple[StudyScope, ...]:
    """O escopo geral e um por linguagem (alfabético); escopo sem PR é omitido."""
    scopes = [StudyScope(_LEVEL_GENERAL, "geral", tuple(rows))]
    by_language: dict[Language, list[PullRequestSarRecord]] = defaultdict(list)
    for row in rows:
        by_language[row.language].append(row)
    scopes.extend(
        StudyScope(_LEVEL_LANGUAGE, language.value, tuple(by_language[language]))
        for language in sorted(by_language, key=lambda item: item.value)
    )
    return tuple(scopes)


def repository_scopes(rows: Sequence[PullRequestSarRecord]) -> tuple[StudyScope, ...]:
    """Um escopo por repositório, em ordem alfabética."""
    by_repo: dict[str, list[PullRequestSarRecord]] = defaultdict(list)
    for row in rows:
        by_repo[row.repo_id.value].append(row)
    return tuple(
        StudyScope(_LEVEL_REPOSITORY, repo, tuple(by_repo[repo])) for repo in sorted(by_repo)
    )


def _order(row: PullRequestSarRecord) -> tuple[str, int]:
    return (row.repo_id.value, row.pr_id)
