from pathlib import Path

from revarq.config.loader import load_config
from revarq.domain.models.member import Member

_EXAMPLE = Path(__file__).resolve().parents[3] / "revarq.example.toml"


def test_example_config_is_valid() -> None:
    config = load_config(_EXAMPLE)

    assert config.run.member is Member.P1
    assert config.run.seed == 42
    assert config.storage.adapter == "csv"
