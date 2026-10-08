import json
from pathlib import Path

import pytest

from revarq.adapters.extractors.python_snapshot_extractor import PythonSnapshotExtractor
from revarq.adapters.extractors.typescript_snapshot_extractor import TypeScriptSnapshotExtractor
from revarq.domain.models.language import Language
from revarq.factories.extractor_factory import ExtractorFactory
from revarq.ports.command_runner import CommandResult
from tests.fakes.extractors_config_builders import build_extractors_config
from tests.fakes.fake_command_runner import FakeCommandRunner

_EXPECTED = {
    Language.TYPESCRIPT: TypeScriptSnapshotExtractor,
    Language.PYTHON: PythonSnapshotExtractor,
}


@pytest.mark.parametrize("language", list(Language))
def test_each_language_gets_its_snapshot_extractor(language: Language) -> None:
    factory = ExtractorFactory(build_extractors_config(), FakeCommandRunner([]))

    assert type(factory.snapshot_for_language(language)) is _EXPECTED[language]


def test_every_language_is_covered() -> None:
    assert set(_EXPECTED) == set(Language)


def test_the_typescript_snapshot_extractor_uses_the_configured_tool(tmp_path: Path) -> None:
    runner = FakeCommandRunner([CommandResult(json.dumps({"modules": []}), "")])
    config = build_extractors_config(
        dependency_cruiser_version="17.0.1", command_timeout_seconds=7.0
    )

    extraction = (
        ExtractorFactory(config, runner)
        .snapshot_for_language(Language.TYPESCRIPT)
        .extract(tmp_path, ())
    )

    args, _, timeout, _ = runner.calls[0]
    assert "dependency-cruiser@17.0.1" in args
    assert timeout == 7.0
    assert extraction.tool.startswith("dependency-cruiser 17.0.1")
    assert extraction.unresolved == ()


def test_the_python_snapshot_extractor_wraps_grimp(tmp_path: Path) -> None:
    runner = FakeCommandRunner([])

    extraction = (
        ExtractorFactory(build_extractors_config(), runner)
        .snapshot_for_language(Language.PYTHON)
        .extract(tmp_path, ())
    )

    assert extraction.tool.startswith("grimp ")
    assert extraction.unresolved == ()
