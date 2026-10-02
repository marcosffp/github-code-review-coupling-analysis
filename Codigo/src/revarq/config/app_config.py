"""Configuração tipada do pipeline."""

from dataclasses import dataclass
from pathlib import Path

from revarq.config.bots_config import BotsConfig
from revarq.config.extractors_config import ExtractorsConfig
from revarq.config.github_config import GitHubConfig
from revarq.config.selection_config import SelectionConfig
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.models.member import Member
from revarq.domain.rules.pull_request_type_table import PullRequestTypeTable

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
    bots: BotsConfig
    pr_type_table: PullRequestTypeTable
