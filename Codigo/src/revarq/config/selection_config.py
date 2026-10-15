"""Configuração tipada da seção ``[selection]``."""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from pathlib import Path

from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.criteria.structure_thresholds import StructureThresholds
from revarq.domain.errors import ConfigurationError

__all__ = ["SelectionConfig", "SelectionMode"]

_MAX_SEARCH_LIMIT = 1000
_SPLITS = ("round_robin",)


class SelectionMode(StrEnum):
    """``protocol`` é a seleção da seção 5 do protocolo; ``pilot`` é o sorteio do piloto."""

    PROTOCOL = "protocol"
    PILOT = "pilot"


@dataclass(frozen=True, slots=True)
class SelectionConfig:
    """``mode`` vazio vale ``protocol`` quando ``[study]`` está configurado e ``pilot`` senão
    (veja ``resolved_mode``). Os limiares do funil
    (``thresholds``) e os da estrutura (``structure``) vêm do protocolo; ``pilot_prs`` é o número
    de PRs do piloto estrutural por candidato; ``batch_factor`` multiplica ``jobs`` no tamanho do
    lote do percurso (veja ``ShuffledWalk``) e ``prefilter_batch`` é quantos candidatos entram em
    cada consulta GraphQL em lote de metadados e contagem da janela; ``measures_cache``
    reaproveita as medidas gravadas entre execuções.
    """

    search_limit: int = 1000
    starters_per_language: int = 20
    reserves_per_language: int = 4
    releases_per_repo: int = 6
    delta_sample_size: int = 3
    stop_when_ready: bool = False
    mode: SelectionMode | None = None
    target_per_language: int = 25
    split: str = "round_robin"
    list_min_stars: int = 100
    list_dates: tuple[date, ...] = ()
    excluded_repos_file: Path | None = None
    thresholds: FunnelThresholds = field(default_factory=FunnelThresholds)
    structure: StructureThresholds = field(default_factory=StructureThresholds)
    pilot_prs: int = 20
    batch_factor: int = 4
    prefilter_batch: int = 20
    measures_cache: bool = True

    def __post_init__(self) -> None:
        for name in (
            "search_limit",
            "starters_per_language",
            "reserves_per_language",
            "releases_per_repo",
            "delta_sample_size",
            "target_per_language",
            "pilot_prs",
            "batch_factor",
            "prefilter_batch",
        ):
            _require_minimum(f"selection.{name}", getattr(self, name), 1)
        _require_minimum("selection.list_min_stars", self.list_min_stars, 0)
        self._require_consistent_pilot()
        if self.split not in _SPLITS:
            raise ConfigurationError(f"selection.split must be one of: {', '.join(_SPLITS)}")
        if tuple(sorted(set(self.list_dates))) != self.list_dates:
            raise ConfigurationError("selection.list_dates must be increasing, without repeats")

    def resolved_mode(self, study_configured: bool) -> SelectionMode:
        if self.mode is not None:
            return self.mode
        return SelectionMode.PROTOCOL if study_configured else SelectionMode.PILOT

    def _require_consistent_pilot(self) -> None:
        if self.search_limit > _MAX_SEARCH_LIMIT:
            raise ConfigurationError(f"selection.search_limit must be at most {_MAX_SEARCH_LIMIT}")
        if self.starters_per_language % 2 != 0:
            raise ConfigurationError(
                "selection.starters_per_language must be even (two members per language)"
            )
        if self.releases_per_repo < 2:  # noqa: PLR2004 - uma janela precisa de duas releases
            raise ConfigurationError("selection.releases_per_repo must be at least 2")
        if self.starters_per_language + self.reserves_per_language > self.search_limit:
            raise ConfigurationError(
                "selection.starters_per_language + selection.reserves_per_language "
                "must not exceed selection.search_limit"
            )


def _require_minimum(key: str, value: int, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigurationError(f"{key} must be an integer")
    if value < minimum:
        raise ConfigurationError(f"{key} must be at least {minimum}")
