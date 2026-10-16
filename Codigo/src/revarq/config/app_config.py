"""Configuração tipada do pipeline."""

from dataclasses import dataclass, field
from pathlib import Path

from revarq.config.bots_config import BotsConfig
from revarq.config.extractors_config import ExtractorsConfig
from revarq.config.github_config import GitHubConfig
from revarq.config.preflight_config import PreflightConfig
from revarq.config.selection_config import SelectionConfig
from revarq.config.study_config import StudyConfig
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.models.invariants import require_jobs
from revarq.domain.models.member import Member
from revarq.domain.rules.pull_request_type_table import PullRequestTypeTable

__all__ = ["AUTO", "AppConfig", "RunConfig", "StorageConfig"]

AUTO = 0
"""Valor de ``jobs`` e de ``local_workers`` que pede o cálculo pela máquina e pelos tokens."""


@dataclass(frozen=True, slots=True)
class RunConfig:
    """``members`` são os integrantes do grupo, na ordem em que recebem os repositórios; sem a
    chave ``[run] members`` valem ``P1`` a ``P6``. ``member`` é quem roda este processo."""

    member: Member
    data_dir: Path
    seed: int
    jobs: int = 1
    members: tuple[Member, ...] = tuple(Member)
    local_workers: int = AUTO
    threads_per_token: int = 2

    def __post_init__(self) -> None:
        try:
            if self.jobs != AUTO:
                require_jobs(self.jobs, "run.jobs")
            require_jobs(self.threads_per_token, "run.threads_per_token")
            if self.local_workers != AUTO:
                require_jobs(self.local_workers, "run.local_workers")
        except ContractViolation as error:
            raise ConfigurationError(str(error)) from error
        object.__setattr__(self, "members", tuple(self.members))
        self._require_valid_members()

    def _require_valid_members(self) -> None:
        if not self.members:
            raise ConfigurationError("run.members must not be empty")
        if len(set(self.members)) != len(self.members):
            raise ConfigurationError("run.members must not repeat names")
        if self.member not in self.members:
            listed = ", ".join(member.value for member in self.members)
            raise ConfigurationError(
                f"run.member {self.member.value!r} is not one of run.members: {listed}"
            )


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
    study: StudyConfig = field(default_factory=StudyConfig)
    analysis: AnalysisSettings = field(default_factory=AnalysisSettings)
    preflight: PreflightConfig = field(default_factory=PreflightConfig)
    config_hash: str = field(default="desconhecida", compare=False)
