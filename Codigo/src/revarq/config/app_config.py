"""Configuração tipada do pipeline."""

from dataclasses import dataclass
from pathlib import Path

from revarq.config.extractors_config import ExtractorsConfig
from revarq.config.github_config import GitHubConfig
from revarq.config.selection_config import SelectionConfig
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.models.member import Member

__all__ = ["AppConfig", "RunConfig", "StorageConfig"]


@dataclass(frozen=True, slots=True)
class RunConfig:
    member: Member
    data_dir: Path
    seed: int


@dataclass(frozen=True, slots=True)
class StorageConfig:
    adapter: str


@dataclass(frozen=True, slots=True)
class AppConfig:
    run: RunConfig
    storage: StorageConfig
    github: GitHubConfig
    extractors: ExtractorsConfig
    selection: SelectionConfig
    criteria: AcceptanceThresholds
