"""Carrega ``revarq.toml`` para ``AppConfig``."""

from dataclasses import Field, fields, replace
from datetime import date
from pathlib import Path
from typing import Any

from revarq.config.app_config import AUTO, AppConfig, RunConfig, StorageConfig
from revarq.config.bots_config import BotsConfig
from revarq.config.extractors_config import (
    DEFAULT_GIT_CONCURRENCY,
    DEFAULT_GIT_RETRIES,
    ExtractorsConfig,
)
from revarq.config.fingerprint import config_fingerprint
from revarq.config.github_config import (
    DEFAULT_MAX_OUTAGE_SECONDS,
    GitHubConfig,
    GitHubStrategies,
    GitHubStrategy,
)
from revarq.config.pr_type_table_loader import load_pr_type_table
from revarq.config.preflight_config import PreflightConfig
from revarq.config.selection_config import SelectionConfig, SelectionMode
from revarq.config.study_config import StudyConfig
from revarq.config.toml_section import TomlSection
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.structure_thresholds import StructureThresholds
from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.rules.pull_request_type_table import (
    DEFAULT_PR_TYPE_TABLE,
    PullRequestTypeTable,
)
from revarq.domain.study.sar_weights import SAR_FACTORS, SarWeights

__all__ = ["load_config"]

_REMOVED_EXTRACTOR_KEYS = ("depends_jar", "depends_heap", "java_executable")
_FLOAT_FIELDS = frozenset({"min_reviewed_ratio", "max_bot_ratio", "min_merged_at_ratio"})


def load_config(path: Path) -> AppConfig:
    root = TomlSection.load(path)
    config = replace(_parse_root(root, path), config_hash=config_fingerprint(path))
    _require_consistent(config.selection, config.criteria)
    return config


def _parse_root(root: TomlSection, path: Path) -> AppConfig:
    return AppConfig(
        run=_parse_run(root.section("run"), path.parent),
        storage=_parse_storage(root.section("storage")),
        github=_parse_github(root.section("github")),
        extractors=_parse_extractors(root.section("extractors")),
        selection=_parse_selection(root.section("selection"), path.parent),
        criteria=_parse_criteria(root.section("criteria")),
        bots=_parse_bots(root.section("bots")),
        pr_type_table=_parse_pr_type_table(root.section("run"), path.parent),
        study=_parse_study(root),
        analysis=_parse_analysis(root),
        preflight=_parse_preflight(root, path.parent),
    )


def _parse_run(section: TomlSection, base_dir: Path) -> RunConfig:
    return RunConfig(
        member=section.member("member"),
        members=section.members("members") if section.has("members") else tuple(Member),
        data_dir=(base_dir / section.string("data_dir")).resolve(),
        seed=section.integer("seed"),
        jobs=section.integer("jobs") if section.has("jobs") else 1,
        local_workers=section.integer("local_workers") if section.has("local_workers") else AUTO,
        threads_per_token=(
            section.integer("threads_per_token") if section.has("threads_per_token") else 2
        ),
    )


def _parse_storage(section: TomlSection) -> StorageConfig:
    return StorageConfig(adapter=section.string("adapter"))


def _parse_github(section: TomlSection) -> GitHubConfig:
    return GitHubConfig(
        tokens_env=section.string("tokens_env"),
        api_url=section.string("api_url"),
        graphql_url=section.string("graphql_url"),
        rate_limit_floor=section.integer("rate_limit_floor"),
        max_retries=section.integer("max_retries"),
        max_rate_limit_waits=section.integer("max_rate_limit_waits"),
        timeout_seconds=section.number("timeout_seconds"),
        pull_request_page_size=section.integer("pull_request_page_size"),
        strategies=_parse_github_strategies(section.section("strategies")),
        manifest_files=_parse_manifest_files(section.section("manifest_files")),
        max_outage_seconds=(
            section.integer("max_outage_seconds")
            if section.has("max_outage_seconds")
            else DEFAULT_MAX_OUTAGE_SECONDS
        ),
        disabled_tokens=(
            section.string_list("disabled_tokens") if section.has("disabled_tokens") else ()
        ),
        max_lanes=section.integer("max_lanes") if section.has("max_lanes") else 0,
    )


def _parse_github_strategies(section: TomlSection) -> GitHubStrategies:
    return GitHubStrategies(
        repository_search=section.choice("repository_search", GitHubStrategy),
        repository_info=section.choice("repository_info", GitHubStrategy),
        releases=section.choice("releases", GitHubStrategy),
        pull_requests=section.choice("pull_requests", GitHubStrategy),
    )


def _parse_manifest_files(section: TomlSection) -> dict[Language, tuple[str, ...]]:
    _reject_removed_keys(section, "github.manifest_files", ("java",))
    return {language: section.string_list(language.value) for language in Language}


def _parse_extractors(section: TomlSection) -> ExtractorsConfig:
    _reject_removed_keys(section, "extractors", _REMOVED_EXTRACTOR_KEYS)
    return ExtractorsConfig(
        dependency_cruiser_version=section.string("dependency_cruiser_version"),
        typescript_version=section.string("typescript_version"),
        npx_executable=section.string("npx_executable"),
        git_executable=section.string("git_executable"),
        command_timeout_seconds=section.number("command_timeout_seconds"),
        clone_timeout_seconds=section.number("clone_timeout_seconds"),
        git_concurrency=_optional_integer(section, "git_concurrency", DEFAULT_GIT_CONCURRENCY),
        git_retries=_optional_integer(section, "git_retries", DEFAULT_GIT_RETRIES),
    )


def _optional_integer(section: TomlSection, key: str, default: int) -> int:
    return section.integer(key) if section.has(key) else default


def _parse_selection(section: TomlSection, base_dir: Path) -> SelectionConfig:
    if section.has("prs_per_repo"):
        raise ConfigurationError(
            "selection.prs_per_repo was removed: the collection is now a census of every merged "
            "pull request, with no per-repository sample (protocol L1/L6/D2); "
            "delete the key from revarq.toml"
        )
    defaults = SelectionConfig()
    return SelectionConfig(
        search_limit=section.integer("search_limit"),
        starters_per_language=section.integer("starters_per_language"),
        reserves_per_language=section.integer("reserves_per_language"),
        releases_per_repo=section.integer("releases_per_repo"),
        delta_sample_size=section.integer("delta_sample_size"),
        stop_when_ready=(
            section.boolean("stop_when_ready") if section.has("stop_when_ready") else False
        ),
        mode=section.choice("mode", SelectionMode) if section.has("mode") else None,
        target_approved=_optional_integer(section, "target_approved", defaults.target_approved),
        split=section.string("split") if section.has("split") else defaults.split,
        partition_salt=(
            section.string("partition_salt")
            if section.has("partition_salt")
            else defaults.partition_salt
        ),
        own_partition=(section.boolean("own_partition") if section.has("own_partition") else False),
        partition_margin=(
            section.number("partition_margin")
            if section.has("partition_margin")
            else defaults.partition_margin
        ),
        walk_batch_floor=_optional_integer(section, "walk_batch_floor", defaults.walk_batch_floor),
        list_min_stars=_optional_integer(section, "list_min_stars", defaults.list_min_stars),
        list_max_stars=(
            section.integer("list_max_stars") if section.has("list_max_stars") else None
        ),
        list_dates=_list_dates(section),
        excluded_repos_file=_excluded_file(section, base_dir),
        thresholds=_parse_funnel_thresholds(section),
        structure=_parse_structure_thresholds(section),
        pilot_prs=_optional_integer(section, "pilot_prs", defaults.pilot_prs),
    )


def _list_dates(section: TomlSection) -> tuple[date, ...]:
    if not section.has("list_dates"):
        return ()
    try:
        return tuple(date.fromisoformat(item) for item in section.string_list("list_dates"))
    except ValueError as error:
        raise ConfigurationError("selection.list_dates must be ISO dates") from error


def _excluded_file(section: TomlSection, base_dir: Path) -> Path | None:
    if not section.has("excluded_repos_file"):
        return None
    raw = section.string("excluded_repos_file")
    if not raw.strip():
        raise ConfigurationError("selection.excluded_repos_file must not be blank")
    return (base_dir / raw).resolve()


def _parse_funnel_thresholds(section: TomlSection) -> FunnelV13Thresholds:
    defaults = FunnelV13Thresholds()
    values: dict[str, Any] = {}
    for field in fields(FunnelV13Thresholds):
        if not section.has(field.name):
            continue
        default = getattr(defaults, field.name)
        if isinstance(default, date):
            values[field.name] = section.iso_date(field.name)
        elif isinstance(default, int):
            values[field.name] = section.integer(field.name)
        else:
            values[field.name] = section.number(field.name)
    try:
        return FunnelV13Thresholds(**values)
    except ContractViolation as error:
        raise ConfigurationError(f"selection: {error}") from error


def _parse_structure_thresholds(section: TomlSection) -> StructureThresholds:
    defaults = StructureThresholds()
    values: dict[str, Any] = {}
    for field in fields(StructureThresholds):
        if not section.has(field.name):
            continue
        if isinstance(getattr(defaults, field.name), int):
            values[field.name] = section.integer(field.name)
        else:
            values[field.name] = section.number(field.name)
    try:
        return StructureThresholds(**values)
    except ContractViolation as error:
        raise ConfigurationError(f"selection: {error}") from error


def _parse_criteria(section: TomlSection) -> AcceptanceThresholds:
    values: dict[str, Any] = {
        field.name: _criteria_value(section, field) for field in fields(AcceptanceThresholds)
    }
    for name, value in values.items():
        _check_threshold(name, value)
    try:
        return AcceptanceThresholds(**values)
    except ContractViolation as error:
        raise ConfigurationError(f"criteria: {error}") from error


def _criteria_value(section: TomlSection, field: Field[object]) -> int | float:
    if field.name in _FLOAT_FIELDS:
        return section.number(field.name)
    return section.integer(field.name)


def _require_consistent(selection: SelectionConfig, criteria: AcceptanceThresholds) -> None:
    """Confere as regras que cruzam ``[selection]`` e ``[criteria]``."""
    if criteria.window_count != selection.releases_per_repo - 1:
        raise ConfigurationError(
            "criteria.window_count must equal selection.releases_per_repo - 1: "
            f"{criteria.window_count} != {selection.releases_per_repo} - 1"
        )
    if criteria.min_stable_releases < selection.releases_per_repo:
        raise ConfigurationError(
            "criteria.min_stable_releases must be at least selection.releases_per_repo: "
            f"{criteria.min_stable_releases} < {selection.releases_per_repo}"
        )


def _check_threshold(name: str, value: Any) -> None:
    """Valida o campo sozinho para que o erro aponte ``criteria.<campo>``."""
    try:
        AcceptanceThresholds(**{name: value})
    except ContractViolation as error:
        raise ConfigurationError(f"criteria.{name}: {error}") from error


def _parse_bots(section: TomlSection) -> BotsConfig:
    return BotsConfig(
        extra_logins=section.string_list("extra_logins"),
        ai_agent_logins=(
            section.string_list("ai_agent_logins") if section.has("ai_agent_logins") else ()
        ),
    )


def _parse_study(root: TomlSection) -> StudyConfig:
    """A seção ``[study]`` é opcional; ausente, valem os padrões e o piloto não muda."""
    if not root.has("study"):
        return StudyConfig()
    section = root.section("study")
    defaults = StudyConfig()
    return StudyConfig(
        window_end=section.iso_date("window_end") if section.has("window_end") else None,
        window_days=_optional_integer(section, "window_days", defaults.window_days),
        window_count=_optional_integer(section, "window_count", defaults.window_count),
        unresolved_ratio_max=_optional_number(
            section, "unresolved_ratio_max", defaults.unresolved_ratio_max
        ),
        diff_local_gate_prs=_optional_integer(
            section, "diff_local_gate_prs", defaults.diff_local_gate_prs
        ),
        diff_local_min_agreement=_optional_number(
            section, "diff_local_min_agreement", defaults.diff_local_min_agreement
        ),
        large_pr_files=_optional_integer(section, "large_pr_files", defaults.large_pr_files),
        sar_weights=_parse_sar_weights(section, defaults.sar_weights),
        snapshot_grid=(
            section.string("snapshot_grid")
            if section.has("snapshot_grid")
            else defaults.snapshot_grid
        ),
    )


def _parse_sar_weights(study: TomlSection, default: SarWeights) -> SarWeights:
    """``[study.sar]``: um peso e uma justificativa por fator, tudo ou nada.

    Pesos sem justificativa (ou o contrário) não valem: o professor pediu que cada peso venha com
    o motivo, e um valor [P] pela metade congelaria sem ele. Ausente a seção, valem os pesos
    declarados no documento v1.3.
    """
    if not study.has("sar"):
        return default
    section = study.section("sar")
    reasons = section.section("justifications")
    try:
        return SarWeights(
            **{factor: section.number(factor) for factor in SAR_FACTORS},
            justifications={factor: reasons.string(factor) for factor in SAR_FACTORS},
        )
    except ContractViolation as violation:
        raise ConfigurationError(f"study.sar: {violation}") from violation


def _parse_preflight(root: TomlSection, base_dir: Path) -> PreflightConfig:
    """A seção ``[preflight]`` é opcional; ausente, valem os mínimos do documento v1.3."""
    if not root.has("preflight"):
        return PreflightConfig()
    section = root.section("preflight")
    defaults = PreflightConfig()
    registry = section.string("accounts_registry") if section.has("accounts_registry") else None
    return PreflightConfig(
        min_cpu_count=_optional_integer(section, "min_cpu_count", defaults.min_cpu_count),
        min_free_disk_gb=_optional_number(section, "min_free_disk_gb", defaults.min_free_disk_gb),
        required_node_major=_optional_integer(
            section, "required_node_major", defaults.required_node_major
        ),
        expected_config_hash=_optional_text(section, "expected_config_hash"),
        expected_bots_hash=_optional_text(section, "expected_bots_hash"),
        smoke_repo=_optional_text(section, "smoke_repo"),
        accounts_registry=None if registry is None else (base_dir / registry).resolve(),
    )


def _optional_text(section: TomlSection, key: str) -> str | None:
    if not section.has(key):
        return None
    value = section.string(key).strip()
    return value or None


def _parse_analysis(root: TomlSection) -> AnalysisSettings:
    """A seção ``[analysis]`` é opcional; ausente, valem os padrões do protocolo."""
    if not root.has("analysis"):
        return AnalysisSettings()
    section = root.section("analysis")
    defaults = AnalysisSettings()
    try:
        return AnalysisSettings(
            bootstrap_replicates=_optional_integer(
                section, "bootstrap_replicates", defaults.bootstrap_replicates
            ),
            reliability_min=_optional_number(section, "reliability_min", defaults.reliability_min),
            mde_target=_optional_number(section, "mde_target", defaults.mde_target),
            min_prs_per_unit=_optional_integer(
                section, "min_prs_per_unit", defaults.min_prs_per_unit
            ),
            growth_clip_percentiles=_optional_clip(section, defaults.growth_clip_percentiles),
        )
    except ContractViolation as error:
        raise ConfigurationError(str(error)) from error


def _optional_clip(section: TomlSection, default: tuple[float, float]) -> tuple[float, float]:
    if not section.has("growth_clip_percentiles"):
        return default
    values = section.number_list("growth_clip_percentiles")
    if len(values) != len(default):
        raise ConfigurationError(
            "analysis.growth_clip_percentiles must be two increasing numbers between 0 and 100"
        )
    return (values[0], values[1])


def _optional_number(section: TomlSection, key: str, default: float) -> float:
    return section.number(key) if section.has(key) else default


def _parse_pr_type_table(run: TomlSection, base_dir: Path) -> PullRequestTypeTable:
    if not run.has("pr_type_table"):
        return DEFAULT_PR_TYPE_TABLE
    raw = run.string("pr_type_table")
    if not raw.strip():
        raise ConfigurationError("run.pr_type_table must not be blank")
    return load_pr_type_table((base_dir / raw).resolve())


def _reject_removed_keys(section: TomlSection, prefix: str, removed: tuple[str, ...]) -> None:
    """Chave do Java no ``revarq.toml`` é recusada, nunca ignorada em silêncio."""
    for key in removed:
        if section.has(key):
            raise ConfigurationError(
                f"{prefix}.{key} was removed: Java is out of the study (protocol L15/D1); "
                f"delete the key from revarq.toml"
            )
