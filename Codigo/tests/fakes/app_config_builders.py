"""Configuração completa para testes, a partir do ``revarq.example.toml``."""

from pathlib import Path

from revarq.config.app_config import AppConfig
from revarq.config.loader import load_config
from revarq.domain.models.member import Member

__all__ = ["EXAMPLE_CONFIG", "build_app_config"]

EXAMPLE_CONFIG = Path(__file__).resolve().parents[2] / "revarq.example.toml"


def build_app_config(
    directory: Path, member: Member = Member.P1, adapter: str = "csv"
) -> AppConfig:
    """Config do exemplo com o integrante dado e ``data_dir`` em ``directory/data``."""
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    text = text.replace('member = "P1"', f'member = "{member.value}"')
    text = text.replace('data_dir = "../dados"', 'data_dir = "data"')
    text = text.replace('adapter = "csv"', f'adapter = "{adapter}"')
    path = directory / "revarq.toml"
    path.write_text(text, encoding="utf-8")
    return load_config(path)
