"""Construtores compartilhados da configuração ``[extractors]`` nos testes."""

from dataclasses import replace
from pathlib import Path

from revarq.config.extractors_config import ExtractorsConfig

__all__ = ["EXTRACTORS_TOML", "build_extractors_config", "with_extractors_section"]

EXTRACTORS_TOML = """
[extractors]
depends_jar = "../ferramentas/depends/depends.jar"
depends_heap = "4g"
java_executable = "java"
dependency_cruiser_version = "18.5.0"
typescript_version = "5.9.3"
npx_executable = "npx"
git_executable = "git"
command_timeout_seconds = 1800
clone_timeout_seconds = 1800
"""


def with_extractors_section(toml: str) -> str:
    return toml + EXTRACTORS_TOML


def build_extractors_config(**overrides: object) -> ExtractorsConfig:
    config = ExtractorsConfig(
        depends_jar=Path("/tools/depends/depends.jar"),
        depends_heap="4g",
        java_executable="java",
        dependency_cruiser_version="18.5.0",
        typescript_version="5.9.3",
        npx_executable="npx",
        git_executable="git",
        command_timeout_seconds=1800.0,
        clone_timeout_seconds=1800.0,
    )
    return replace(config, **overrides)  # type: ignore[arg-type]
