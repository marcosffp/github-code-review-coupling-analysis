"""Erros do pipeline, classificados pelo tratamento que recebem."""

__all__ = [
    "ConfigurationError",
    "ContractViolation",
    "PermanentError",
    "RevarqError",
    "TransientError",
]


class RevarqError(Exception):
    """Base de todos os erros do pipeline."""


class TransientError(RevarqError):
    """Falha temporária que pode dar certo se repetida (rede, rate limit)."""


class PermanentError(RevarqError):
    """Falha de uma unidade de trabalho que não muda se repetida."""


class ContractViolation(RevarqError):
    """Dado que quebra o contrato de dados; a etapa deve abortar."""


class ConfigurationError(RevarqError):
    """Configuração inválida ou ausente."""
