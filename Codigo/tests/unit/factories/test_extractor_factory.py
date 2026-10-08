import json
import sys
from pathlib import Path

import pytest

from revarq.adapters.extractors.dependency_cruiser_extractor import DependencyCruiserExtractor
from revarq.adapters.extractors.grimp_extractor import GrimpExtractor
from revarq.domain.models.language import Language
from revarq.factories.extractor_factory import ExtractorFactory
from revarq.ports.command_runner import CommandResult
from tests.fakes.extractors_config_builders import build_extractors_config
from tests.fakes.fake_command_runner import FakeCommandRunner

_ROOT = Path("/work/repo")
_EXPECTED = {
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
