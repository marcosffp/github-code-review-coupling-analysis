"""Testes do DependsExtractor.

A fixture ``depends_file.json`` segue o formato do Depends 0.9.x (schemaVersion, name,
variables, cells com ``values`` por tipo). O formato é o conhecido do JSON de arquivos;
os caminhos absolutos são simulados. A fixture tem 1 variável fora da raiz
(``/opt/other/Outside.java``) e, portanto, 1 aresta descartada.
"""

import json
import zipfile
from collections.abc import Sequence
from pathlib import Path

import pytest

from revarq.adapters.extractors.depends_extractor import DependsExtractor
from revarq.domain.errors import ConfigurationError, PermanentError
from revarq.domain.models.file_edge import FileEdge
from revarq.ports.command_runner import CommandResult
from tests.fakes.fake_command_runner import FakeCommandRunner, ScriptItem

_FIXTURE = Path(__file__).parents[3] / "fixtures" / "extractors" / "depends_file.json"
_ROOT = Path("/work/repo")
_EMPTY = CommandResult("", "")


def _write_output(content: str, name: str = "deps.json") -> ScriptItem:
    def write(args: Sequence[str], cwd: Path) -> CommandResult:
        output_dir = Path(args[args.index("-d") + 1])
        (output_dir / name).write_text(content, encoding="utf-8")
        return _EMPTY

    return write


def _fixture_output() -> ScriptItem:
    return _write_output(_FIXTURE.read_text(encoding="utf-8"))


def _jar(tmp_path: Path, name: str = "depends-0.9.7.jar", manifest: str | None = None) -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as archive:
        if manifest is not None:
            archive.writestr("META-INF/MANIFEST.MF", manifest)
        else:
            archive.writestr("placeholder.txt", "x")
    return path


def _extractor(runner: FakeCommandRunner, jar: Path) -> DependsExtractor:
    return DependsExtractor(runner, "java", jar, "4g", 600.0)


def test_runs_the_exact_command(tmp_path: Path) -> None:
    jar = _jar(tmp_path)
    runner = FakeCommandRunner([_fixture_output()])

    _extractor(runner, jar).extract(_ROOT, ())

    args, cwd, timeout, env = runner.calls[0]
    output_dir = args[args.index("-d") + 1]
    assert args == (
        "java",
        "-Xmx4g",
        "-jar",
        str(jar),
        "java",
        str(_ROOT),
        "deps",
        "-f",
        "json",
        "-g",
        "file",
        "-d",
        output_dir,
    )
    assert (cwd, timeout, env) == (_ROOT, 600.0, None)
    assert not Path(output_dir).exists()
    runner.assert_exhausted()


def test_parses_fixture_into_relative_deduplicated_edges(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_fixture_output()])

    extraction = _extractor(runner, _jar(tmp_path)).extract(_ROOT, ())

    base = "src/main/java/com/acme"
    assert extraction.tool == "depends 0.9.7"
    # Outside.java is outside the root: its edge is dropped (1 dropped path).
    assert extraction.edges == (
        FileEdge(f"{base}/App.java", f"{base}/Service.java"),
        FileEdge(f"{base}/Service.java", f"{base}/Repo.java"),
    )


def test_keeps_relative_paths_and_normalises_separators(tmp_path: Path) -> None:
    document = {
        "variables": ["a/One.java", "./b\\Two.java", "../up/Three.java"],
        "cells": [
            {"src": 0, "dest": 1, "values": {"Import": 1.0}},
            {"src": 0, "dest": 2, "values": {"Import": 1.0}},
        ],
    }
    runner = FakeCommandRunner([_write_output(json.dumps(document))])

    extraction = _extractor(runner, _jar(tmp_path)).extract(_ROOT, ())

    assert extraction.edges == (FileEdge("a/One.java", "b/Two.java"),)


def test_falls_back_to_the_only_json_file(tmp_path: Path) -> None:
    document = {"variables": ["A.java", "B.java"], "cells": [{"src": 0, "dest": 1}]}
    runner = FakeCommandRunner([_write_output(json.dumps(document), name="other.json")])

    extraction = _extractor(runner, _jar(tmp_path)).extract(_ROOT, ())

    assert extraction.edges == (FileEdge("A.java", "B.java"),)


def test_version_comes_from_the_manifest(tmp_path: Path) -> None:
    manifest = "Manifest-Version: 1.0\nImplementation-Version: 0.9.8\n"
    jar = _jar(tmp_path, name="depends.jar", manifest=manifest)
    runner = FakeCommandRunner([_fixture_output()])

    assert _extractor(runner, jar).extract(_ROOT, ()).tool == "depends 0.9.8"


def test_version_comes_from_the_file_name_without_manifest_version(tmp_path: Path) -> None:
    jar = _jar(tmp_path, manifest="Manifest-Version: 1.0\n")
    runner = FakeCommandRunner([_fixture_output()])

    assert _extractor(runner, jar).extract(_ROOT, ()).tool == "depends 0.9.7"


def test_unknown_version_is_a_configuration_error(tmp_path: Path) -> None:
    jar = _jar(tmp_path, name="depends.jar")
    runner = FakeCommandRunner([])

    with pytest.raises(ConfigurationError, match="Depends version"):
        _extractor(runner, jar).extract(_ROOT, ())


def test_non_zip_jar_uses_the_file_name(tmp_path: Path) -> None:
    jar = tmp_path / "depends-1.2.jar"
    jar.write_text("not a zip", encoding="utf-8")
    runner = FakeCommandRunner([_fixture_output()])

    assert _extractor(runner, jar).extract(_ROOT, ()).tool == "depends 1.2"


def test_missing_jar_is_a_configuration_error(tmp_path: Path) -> None:
    jar = tmp_path / "missing.jar"
    runner = FakeCommandRunner([])

    with pytest.raises(ConfigurationError, match=r"extractors\.depends_jar not found"):
        _extractor(runner, jar).extract(_ROOT, ())
    assert runner.calls == []


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        '{"variables": 1, "cells": []}',
        '{"variables": [], "cells": [1]}',
        '{"variables": ["A.java"], "cells": [{"src": 0, "dest": 5}]}',
        '{"variables": ["A.java"], "cells": [{"src": true, "dest": 0}]}',
    ],
)
def test_invalid_output_is_a_permanent_error(tmp_path: Path, content: str) -> None:
    runner = FakeCommandRunner([_write_output(content)])

    with pytest.raises(PermanentError):
        _extractor(runner, _jar(tmp_path)).extract(_ROOT, ())


def test_missing_output_is_a_permanent_error(tmp_path: Path) -> None:
    runner = FakeCommandRunner([_EMPTY])

    with pytest.raises(PermanentError, match="no usable output"):
        _extractor(runner, _jar(tmp_path)).extract(_ROOT, ())


def test_version_comes_from_the_parent_directory_name(tmp_path: Path) -> None:
    folder = tmp_path / "depends-0.9.7"
    folder.mkdir()
    jar = _jar(folder, name="depends.jar")
    runner = FakeCommandRunner([_fixture_output()])

    assert _extractor(runner, jar).extract(_ROOT, ()).tool == "depends 0.9.7"


def test_unknown_version_message_tells_how_to_fix(tmp_path: Path) -> None:
    jar = _jar(tmp_path, name="depends.jar")

    with pytest.raises(ConfigurationError, match=r"rename the jar to depends-<version>\.jar"):
        _extractor(FakeCommandRunner([]), jar).extract(_ROOT, ())


def test_symlinked_root_is_compared_by_its_real_path(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    document = {
        "variables": [f"{real.resolve()}/A.java", f"{real.resolve()}/B.java"],
        "cells": [{"src": 0, "dest": 1, "values": {"Import": 1.0}}],
    }
    runner = FakeCommandRunner([_write_output(json.dumps(document))])

    extraction = _extractor(runner, _jar(tmp_path)).extract(link, ())

    assert extraction.edges == (FileEdge("A.java", "B.java"),)


def test_no_path_inside_the_root_is_a_permanent_error(tmp_path: Path) -> None:
    document = {"variables": ["/elsewhere/A.java"], "cells": []}
    runner = FakeCommandRunner([_write_output(json.dumps(document))])

    with pytest.raises(PermanentError, match="no files inside the repository root"):
        _extractor(runner, _jar(tmp_path)).extract(_ROOT, ())
