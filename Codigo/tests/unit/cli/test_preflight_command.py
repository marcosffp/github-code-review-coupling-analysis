from pathlib import Path

from revarq.cli.preflight import main
from tests.fakes.app_config_builders import EXAMPLE_CONFIG


def test_a_missing_config_aborts_with_code_two(tmp_path: Path, capsys: object) -> None:
    assert main(["--config", str(tmp_path / "nope.toml")], {}) == 2


def test_a_missing_token_aborts_with_code_two(tmp_path: Path) -> None:
    path = tmp_path / "revarq.toml"
    path.write_text(EXAMPLE_CONFIG.read_text(encoding="utf-8"), encoding="utf-8")

    assert main(["--config", str(path)], {}) == 2
