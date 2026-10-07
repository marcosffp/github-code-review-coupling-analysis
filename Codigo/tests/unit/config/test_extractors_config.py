from pathlib import Path

import pytest

from revarq.domain.errors import ConfigurationError
from tests.fakes.extractors_config_builders import build_extractors_config


def test_valid_configuration_is_accepted() -> None:
    config = build_extractors_config()

    assert config.depends_jar == Path("/tools/depends/depends.jar")
    assert config.depends_heap == "4g"
    assert config.dependency_cruiser_version == "18.5.0"


@pytest.mark.parametrize("heap", ["512m", "4g", "8G", "1024M"])
def test_valid_heap_is_accepted(heap: str) -> None:
    assert build_extractors_config(depends_heap=heap).depends_heap == heap


@pytest.mark.parametrize("heap", ["", "4", "g", "4gb", "-4g", "4.5g", " 4g", "4g\n"])
def test_invalid_heap_is_reported(heap: str) -> None:
    with pytest.raises(ConfigurationError, match=r"extractors\.depends_heap"):
        build_extractors_config(depends_heap=heap)


@pytest.mark.parametrize("version", ["", "18.5", "v18.5.0", "18.5.0-beta", "18.5.0\n", "a.b.c"])
def test_invalid_version_is_reported(version: str) -> None:
    with pytest.raises(ConfigurationError, match=r"extractors\.dependency_cruiser_version"):
        build_extractors_config(dependency_cruiser_version=version)


@pytest.mark.parametrize("field", ["java_executable", "npx_executable", "git_executable"])
@pytest.mark.parametrize("value", ["", "   ", " java", "java "])
def test_invalid_executable_is_reported(field: str, value: str) -> None:
    with pytest.raises(ConfigurationError, match=rf"extractors\.{field}"):
        build_extractors_config(**{field: value})


@pytest.mark.parametrize("field", ["command_timeout_seconds", "clone_timeout_seconds"])
@pytest.mark.parametrize("value", [0.0, -1.0, float("nan"), float("inf"), float("-inf")])
def test_invalid_timeout_is_reported(field: str, value: float) -> None:
    with pytest.raises(ConfigurationError, match=rf"extractors\.{field}"):
        build_extractors_config(**{field: value})


def test_small_positive_timeout_is_accepted() -> None:
    assert build_extractors_config(command_timeout_seconds=0.5).command_timeout_seconds == 0.5


@pytest.mark.parametrize("version", ["", "5.9", "v5.9.3", "5.9.3-beta", "5.9.3\n", "a.b.c"])
def test_invalid_typescript_version_is_reported(version: str) -> None:
    with pytest.raises(ConfigurationError, match=r"extractors\.typescript_version"):
        build_extractors_config(typescript_version=version)


def test_valid_typescript_version_is_accepted() -> None:
    assert build_extractors_config(typescript_version="5.8.3").typescript_version == "5.8.3"


def test_git_gate_defaults() -> None:
    config = build_extractors_config()

    assert config.git_concurrency == 2
    assert config.git_retries == 3


@pytest.mark.parametrize("value", [1, 16])
def test_git_concurrency_bounds_are_accepted(value: int) -> None:
    assert build_extractors_config(git_concurrency=value).git_concurrency == value


@pytest.mark.parametrize("value", [1, 10])
def test_git_retries_bounds_are_accepted(value: int) -> None:
    assert build_extractors_config(git_retries=value).git_retries == value


@pytest.mark.parametrize("value", [0, -1, 17, True, 2.5])
def test_invalid_git_concurrency_names_the_key(value: object) -> None:
    with pytest.raises(ConfigurationError, match=r"extractors\.git_concurrency"):
        build_extractors_config(git_concurrency=value)


@pytest.mark.parametrize("value", [0, -1, 11, True, 2.5])
def test_invalid_git_retries_names_the_key(value: object) -> None:
    with pytest.raises(ConfigurationError, match=r"extractors\.git_retries"):
        build_extractors_config(git_retries=value)
