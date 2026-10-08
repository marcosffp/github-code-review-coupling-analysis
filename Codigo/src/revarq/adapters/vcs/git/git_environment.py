"""Ambiente dos comandos git do pipeline: sem prompt e sem a configuração do usuário."""

import os
from collections.abc import Mapping
from types import MappingProxyType

__all__ = ["NON_INTERACTIVE_GIT_ENV"]

# O pipeline só lê repositórios públicos por HTTPS. Ignorar a configuração do usuário evita que
# ``url.<base>.insteadOf`` troque HTTPS por SSH, pois o GitHub derruba conexões SSH simultâneas.
NON_INTERACTIVE_GIT_ENV: Mapping[str, str] = MappingProxyType(
    {
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
)
