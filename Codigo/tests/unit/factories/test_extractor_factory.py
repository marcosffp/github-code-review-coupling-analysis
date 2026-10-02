import json
import sys
import zipfile
from collections.abc import Sequence
from pathlib import Path

import pytest

from revarq.adapters.extractors.dependency_cruiser_extractor import DependencyCruiserExtractor
from revarq.adapters.extractors.depends_extractor import DependsExtractor
from revarq.adapters.extractors.grimp_extractor import GrimpExtractor
from revarq.domain.models.language import Language
from revarq.factories.extractor_factory import ExtractorFactory
from revarq.ports.command_runner import CommandResult
from tests.fakes.extractors_config_builders import build_extractors_config
from tests.fakes.fake_command_runner import FakeCommandRunner

_ROOT = Path("/work/repo")
_EXPECTED = {
    Language.JAVA: DependsExtractor,
    Language.TYPESCRIPT: DependencyCruiserExtractor,
    Language.PYTHON: GrimpExtractor,
}


def _factory(runner: FakeCommandRunner, **overrides: object) -> ExtractorFactory:
    return ExtractorFactory(build_extractors_config(**overrides), runner)


@pytest.mark.parametrize("language", list(Language))
def test_each_language_gets_its_extractor(language: Language) -> None:
    extractor = _factory(FakeCommandRunner([])).for_language(language)

    assert type(extractor) is _EXPECTED[language]


def test_every_language_is_covered() -> None:
    assert set(_EXPECTED) == set(Language)


def test_depends_takes_its_parameters_from_the_config(tmp_path: Path) -> None:
    jar = tmp_path / "depends-0.9.7.jar"
    with zipfile.ZipFile(jar, "w") as archive:
        archive.writestr("placeholder.txt", "x")

    def write_output(args: Sequence[str], cwd: Path) -> CommandResult:
        output_dir = Path(args[args.index("-d") + 1])
        (output_dir / "deps.json").write_text('{"variables": [], "cells": []}', encoding="utf-8")
        return CommandResult("", "")

    runner = FakeCommandRunner([write_output])
    factory = _factory(
        runner,
        depends_jar=jar,
        depends_heap="2g",
        java_executable="/opt/java",
        command_timeout_seconds=42.0,
    )

    factory.for_language(Language.JAVA).extract(_ROOT, ())

    args, _, timeout, _ = runner.calls[0]
    assert args[:4] == ("/opt/java", "-Xmx2g", "-jar", str(jar))
    assert timeout == 42.0


def test_dependency_cruiser_takes_its_parameters_from_the_config() -> None:
    runner = FakeCommandRunner([CommandResult(json.dumps({"modules": []}), "")])
    factory = _factory(
        runner,
        npx_executable="/opt/npx",
        dependency_cruiser_version="17.0.1",
        command_timeout_seconds=7.0,
    )

    extraction = factory.for_language(Language.TYPESCRIPT).extract(_ROOT, ())

    args, _, timeout, _ = runner.calls[0]
    assert args[0] == "/opt/npx"
    assert "dependency-cruiser@17.0.1" in args
    assert timeout == 7.0
    assert extraction.tool.startswith("dependency-cruiser 17.0.1 (typescript ")


def test_grimp_takes_its_timeout_from_the_config() -> None:
    stdout = json.dumps({"edges": [], "grimp_version": "9.9", "skipped": 0})
    runner = FakeCommandRunner([CommandResult(stdout, "")])
    factory = _factory(runner, command_timeout_seconds=11.0)

    factory.for_language(Language.PYTHON).extract(_ROOT, ("pkg/__init__.py",))

    args, _, timeout, _ = runner.calls[0]
    assert args[0] == sys.executable
    assert timeout == 11.0


def test_dependency_cruiser_takes_the_typescript_version_from_the_config() -> None:
    runner = FakeCommandRunner([CommandResult(json.dumps({"modules": []}), "")])
    factory = _factory(runner, typescript_version="5.8.3")

    extraction = factory.for_language(Language.TYPESCRIPT).extract(_ROOT, ())

    args, _, _, _ = runner.calls[0]
    assert "typescript@5.8.3" in args
    assert extraction.tool.endswith("(typescript 5.8.3)")
