"""Construtores compartilhados da configuração ``[bots]`` nos testes."""

from revarq.config.bots_config import BotsConfig

__all__ = ["BOTS_TOML", "build_bots_config", "with_bots_section"]

BOTS_TOML = """
[bots]
extra_logins = []
"""


def with_bots_section(toml: str) -> str:
    return toml + BOTS_TOML


def build_bots_config(*extra_logins: str, ai_agent_logins: tuple[str, ...] = ()) -> BotsConfig:
    return BotsConfig(extra_logins=extra_logins, ai_agent_logins=ai_agent_logins)
