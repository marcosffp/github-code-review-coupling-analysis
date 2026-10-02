import re

import pytest

from revarq.config.github_config import GitHubStrategy
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.language import Language
from tests.fakes.github_config_builders import build_github_config


def test_valid_configuration_is_accepted() -> None:
    config = build_github_config()

    assert config.strategies.releases is GitHubStrategy.GRAPHQL
    assert config.manifest_files[Language.PYTHON][0] == "pyproject.toml"


@pytest.mark.parametrize(
    ("overrides", "key"),
    [
        ({"rate_limit_floor": -1}, "rate_limit_floor"),
        ({"max_retries": -1}, "max_retries"),
        ({"max_rate_limit_waits": 0}, "max_rate_limit_waits"),
        ({"timeout_seconds": 0.0}, "timeout_seconds"),
        ({"pull_request_page_size": 0}, "pull_request_page_size"),
        ({"pull_request_page_size": 101}, "pull_request_page_size"),
        ({"api_url": "http://api.github.com"}, "api_url"),
        ({"graphql_url": "ftp://x"}, "graphql_url"),
    ],
)
def test_invalid_scalar_is_reported_with_key(overrides: dict[str, object], key: str) -> None:
    with pytest.raises(ConfigurationError, match=key):
        build_github_config(**overrides)


def test_boundary_values_are_accepted() -> None:
    config = build_github_config(
        rate_limit_floor=0, max_retries=0, max_rate_limit_waits=1, pull_request_page_size=100
    )

    assert config.pull_request_page_size == 100


def test_manifest_files_must_cover_every_language() -> None:
    manifests = {Language.JAVA: ("pom.xml",), Language.TYPESCRIPT: ("package.json",)}

    with pytest.raises(ConfigurationError, match=r"manifest_files\.python"):
        build_github_config(manifest_files=manifests)


@pytest.mark.parametrize("names", [("",), ("sub/pom.xml",), ()])
def test_manifest_names_must_be_plain_file_names(names: tuple[str, ...]) -> None:
    manifests = {
        Language.JAVA: names,
        Language.TYPESCRIPT: ("package.json",),
        Language.PYTHON: ("setup.py",),
    }

    with pytest.raises(ConfigurationError, match=r"manifest_files\.java"):
        build_github_config(manifest_files=manifests)


def test_manifest_mapping_is_immutable() -> None:
    config = build_github_config()

    with pytest.raises(TypeError):
        config.manifest_files[Language.JAVA] = ("x",)  # type: ignore[index]


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_tokens_env_is_reported(value: str) -> None:
    with pytest.raises(ConfigurationError, match=r"github\.tokens_env"):
        build_github_config(tokens_env=value)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1.0])
def test_timeout_must_be_finite_and_positive(value: float) -> None:
    with pytest.raises(ConfigurationError, match=r"github\.timeout_seconds"):
        build_github_config(timeout_seconds=value)


@pytest.mark.parametrize("url", ["https://", "https:///graphql", "http://x.com", "api.github.com"])
def test_urls_need_https_scheme_and_host(url: str) -> None:
    with pytest.raises(ConfigurationError, match=r"github\.api_url"):
        build_github_config(api_url=url)


@pytest.mark.parametrize("name", [" ", " pom.xml", "pom.xml ", ".", "..", "a/b", "a\\b"])
def test_manifest_name_is_rejected_and_quoted(name: str) -> None:
    manifests = {
        Language.JAVA: (name,),
        Language.TYPESCRIPT: ("package.json",),
        Language.PYTHON: ("setup.py",),
    }

    with pytest.raises(ConfigurationError, match=re.escape(repr(name))):
        build_github_config(manifest_files=manifests)


def test_duplicate_manifest_names_are_rejected() -> None:
    manifests = {
        Language.JAVA: ("pom.xml", "pom.xml"),
        Language.TYPESCRIPT: ("package.json",),
        Language.PYTHON: ("setup.py",),
    }

    with pytest.raises(ConfigurationError, match=re.escape(repr("pom.xml"))):
        build_github_config(manifest_files=manifests)
