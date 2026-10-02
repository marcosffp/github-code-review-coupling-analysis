"""Evidências de um repositório, obtidas sob demanda pelos critérios."""

from collections.abc import Mapping
from datetime import datetime
from typing import Protocol

from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.window_index import WindowIndex

__all__ = ["RepositoryEvidence"]


class RepositoryEvidence(Protocol):
    """Cada método pode custar chamadas à API; por isso os critérios os consultam sob demanda.

    As implementações devem memoizar cada método, pois vários critérios chamam ``metadata()``.

    As razões (``reviewed_ratio``, ``bot_ratio``, ``merged_at_ratio``) são calculadas sobre os
    PRs integrados nas janelas do estudo. Sem nenhum PR assim, a implementação devolve 0.0 e
    quem deve reprovar o repositório é o C9; note que o C7 roda antes do C9 e, com 0.0, já o
    reprova pela cobertura de revisão.
    """

    def metadata(self) -> RepositoryMetadata: ...

    def now(self) -> datetime: ...

    def stable_release_count(self) -> int: ...

    def merged_prs_last_24_months(self) -> int: ...

    def distinct_human_reviewers(self) -> int: ...

    def reviewed_ratio(self) -> float: ...

    def bot_ratio(self) -> float: ...

    def eligible_prs_per_window(self) -> Mapping[WindowIndex, int]: ...

    def merged_at_ratio(self) -> float: ...

    def module_count(self) -> int: ...

    def extractor_succeeds(self) -> bool: ...
