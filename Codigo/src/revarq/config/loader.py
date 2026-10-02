"""Carrega ``revarq.toml`` para ``AppConfig``."""

from pathlib import Path

from revarq.config.app_config import AppConfig, RunConfig, StorageConfig
from revarq.config.github_config import GitHubConfig, GitHubStrategies, GitHubStrategy
from revarq.config.toml_section import TomlSection
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member

__all__ = ["load_config"]


def load_config(path: Path) -> AppConfig:
    root = TomlSection.load(path)
    return AppConfig(
        run=_parse_run(root.section("run"), path.parent),
        storage=_parse_storage(root.section("storage")),
        github=_parse_github(root.section("github")),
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
