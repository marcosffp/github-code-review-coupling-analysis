import re
from pathlib import Path

import pytest

from revarq.cli.monitor import main
from tests.fakes.app_config_builders import EXAMPLE_CONFIG


def _config(tmp_path: Path) -> Path:
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    text = re.sub(r'^data_dir = "[^"]*"', 'data_dir = "data"', text, flags=re.MULTILINE)
    text = re.sub(r'^adapter = "[^"]*"', 'adapter = "csv"', text, flags=re.MULTILINE)
    path = tmp_path / "revarq.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_missing_config_exits_with_code_two(tmp_path: Path) -> None:
    assert main(["--config", str(tmp_path / "nope.toml")]) == 2


def test_nothing_collected_yet_prints_an_empty_report_without_the_network(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["--config", str(_config(tmp_path)), "--hours-left", "10"])

    output = capsys.readouterr().out
    assert code == 0
    assert "funnel: 0/0 processed, 0/1000 approved, 0 pending" in output
    assert "not measured yet" in output
