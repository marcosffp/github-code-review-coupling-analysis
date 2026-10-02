"""Construtores compartilhados da configuração ``[github]`` nos testes."""

from dataclasses import replace

from revarq.config.github_config import GitHubConfig, GitHubStrategies, GitHubStrategy
from revarq.domain.models.language import Language

__all__ = ["GITHUB_TOML", "build_github_config", "with_github_section"]

GITHUB_TOML = """
[github]
tokens_env = "GITHUB_TOKENS"
api_url = "https://api.github.com"
graphql_url = "https://api.github.com/graphql"
rate_limit_floor = 100
max_retries = 5
max_rate_limit_waits = 10
timeout_seconds = 30
pull_request_page_size = 25

[github.strategies]
repository_search = "rest"
repository_info = "graphql"
releases = "graphql"
pull_requests = "graphql"

[github.manifest_files]
java = ["pom.xml", "build.gradle", "build.gradle.kts"]
typescript = ["package.json"]
python = ["pyproject.toml", "setup.py", "setup.cfg"]
"""


def with_github_section(toml: str) -> str:
    return toml + GITHUB_TOML


def build_github_config(**overrides: object) -> GitHubConfig:
    config = GitHubConfig(
        tokens_env="GITHUB_TOKENS",
        api_url="https://api.github.com",
        graphql_url="https://api.github.com/graphql",
        rate_limit_floor=100,
        max_retries=5,
        max_rate_limit_waits=10,
        timeout_seconds=30.0,
        pull_request_page_size=25,
        strategies=GitHubStrategies(
            repository_search=GitHubStrategy.REST,
            repository_info=GitHubStrategy.GRAPHQL,
            releases=GitHubStrategy.GRAPHQL,
            pull_requests=GitHubStrategy.GRAPHQL,
        ),
        manifest_files={
            Language.JAVA: ("pom.xml", "build.gradle", "build.gradle.kts"),
            Language.TYPESCRIPT: ("package.json",),
            Language.PYTHON: ("pyproject.toml", "setup.py", "setup.cfg"),
        },
    )
    return replace(config, **overrides)  # type: ignore[arg-type]
