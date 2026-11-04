"""Configuração tipada da seção ``[selection]``."""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from pathlib import Path

from revarq.domain.criteria.structure_thresholds import StructureThresholds
from revarq.domain.errors import ConfigurationError
from revarq.domain.funnel.thresholds import FunnelV13Thresholds

__all__ = ["SelectionConfig", "SelectionMode"]

_MAX_SEARCH_LIMIT = 1000
_SPLITS = ("round_robin", "hash")


class SelectionMode(StrEnum):
    """``protocol`` é a seleção da seção 5 do protocolo; ``pilot`` é o sorteio do piloto."""

    PROTOCOL = "protocol"
    PILOT = "pilot"


@dataclass(frozen=True, slots=True)
class SelectionConfig:
    """``mode`` vazio vale ``protocol`` quando ``[study]`` está configurado e ``pilot`` senão
    (veja ``resolved_mode``). Os limiares do funil
    (``thresholds``) e os da estrutura (``structure``) vêm do protocolo; ``pilot_prs`` é o número
    de PRs do piloto estrutural por candidato.

    ``own_partition`` (várias máquinas, uma por integrante): cada processo avalia só os candidatos
    cuja fatia ``SHA-256(partition_salt ‖ repo_id) mod nº de integrantes`` é a do seu
    ``run.member``, na ordem global, em vez de percorrer a lista inteira e repetir o trabalho dos
    outros. A meta de cada um é ``ceil(target_approved / integrantes x (1 + partition_margin))``:
    a sobra cobre a variação entre fatias, para que o prefixo global (seção 4.5) fique resolvido
    em todas elas."""

    search_limit: int = 1000
    starters_per_language: int = 20
    reserves_per_language: int = 4
    releases_per_repo: int = 6
    delta_sample_size: int = 3
    stop_when_ready: bool = False
    mode: SelectionMode | None = None
    target_approved: int = 1000
    split: str = "round_robin"
    partition_salt: str = ""
    own_partition: bool = False
    partition_margin: float = 0.25
    walk_batch_floor: int = 1
    list_min_stars: int = 50
    list_max_stars: int | None = None
    list_dates: tuple[date, ...] = ()
    excluded_repos_file: Path | None = None
    thresholds: FunnelV13Thresholds = field(default_factory=FunnelV13Thresholds)
    structure: StructureThresholds = field(default_factory=StructureThresholds)
    pilot_prs: int = 20

    def __post_init__(self) -> None:
        for name in (
            "search_limit",
            "starters_per_language",
            "reserves_per_language",
            "releases_per_repo",
            "delta_sample_size",
            "target_approved",
            "pilot_prs",
        ):
            _require_minimum(f"selection.{name}", getattr(self, name), 1)
        _require_minimum("selection.list_min_stars", self.list_min_stars, 0)
        self._require_consistent_pilot()
        if self.split not in _SPLITS:
            raise ConfigurationError(f"selection.split must be one of: {', '.join(_SPLITS)}")
        if self.split == "hash" and not self.partition_salt:
            raise ConfigurationError('selection.partition_salt is required when split = "hash"')
        if self.own_partition and not self.partition_salt:
            raise ConfigurationError(
                "selection.partition_salt is required when own_partition = true"
            )
        if not 0 <= self.partition_margin <= 1:
            raise ConfigurationError("selection.partition_margin must be between 0 and 1")
        _require_minimum("selection.walk_batch_floor", self.walk_batch_floor, 1)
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
