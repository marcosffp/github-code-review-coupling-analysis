"""Carrega ``revarq.toml`` para ``AppConfig``."""

from pathlib import Path

from revarq.config.app_config import AppConfig, RunConfig, StorageConfig
from revarq.config.extractors_config import ExtractorsConfig
from revarq.config.github_config import GitHubConfig, GitHubStrategies, GitHubStrategy
from revarq.config.selection_config import SelectionConfig
from revarq.config.toml_section import TomlSection
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member

__all__ = ["load_config"]


def load_config(path: Path) -> AppConfig:
    root = TomlSection.load(path)
    return AppConfig(
        run=_parse_run(root.section("run"), path.parent),
        storage=_parse_storage(root.section("storage")),
        github=_parse_github(root.section("github")),
        extractors=_parse_extractors(root.section("extractors"), path.parent),
        selection=_parse_selection(root.section("selection")),
    )


def _parse_run(section: TomlSection, base_dir: Path) -> RunConfig:
    return RunConfig(
        member=section.choice("member", Member),
        data_dir=(base_dir / section.string("data_dir")).resolve(),
        seed=section.integer("seed"),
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
    )


def _parse_github_strategies(section: TomlSection) -> GitHubStrategies:
    return GitHubStrategies(
        repository_search=section.choice("repository_search", GitHubStrategy),
        repository_info=section.choice("repository_info", GitHubStrategy),
        releases=section.choice("releases", GitHubStrategy),
        pull_requests=section.choice("pull_requests", GitHubStrategy),
    )


def _parse_manifest_files(section: TomlSection) -> dict[Language, tuple[str, ...]]:
    return {language: section.string_list(language.value) for language in Language}


def _parse_extractors(section: TomlSection, base_dir: Path) -> ExtractorsConfig:
    return ExtractorsConfig(
        depends_jar=_parse_depends_jar(section, base_dir),
        depends_heap=section.string("depends_heap"),
        java_executable=section.string("java_executable"),
        dependency_cruiser_version=section.string("dependency_cruiser_version"),
        npx_executable=section.string("npx_executable"),
        git_executable=section.string("git_executable"),
        command_timeout_seconds=section.number("command_timeout_seconds"),
        clone_timeout_seconds=section.number("clone_timeout_seconds"),
    )


def _parse_selection(section: TomlSection) -> SelectionConfig:
    return SelectionConfig(
        search_limit=section.integer("search_limit"),
        starters_per_language=section.integer("starters_per_language"),
        reserves_per_language=section.integer("reserves_per_language"),
        releases_per_repo=section.integer("releases_per_repo"),
        prs_per_repo=section.integer("prs_per_repo"),
        delta_sample_size=section.integer("delta_sample_size"),
    )


def _parse_depends_jar(section: TomlSection, base_dir: Path) -> Path:
    raw = section.string("depends_jar")
    if not raw.strip():
        raise ConfigurationError("extractors.depends_jar must not be blank")
    return (base_dir / raw).resolve()
