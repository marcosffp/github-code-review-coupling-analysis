"""Erros do pipeline, classificados pelo tratamento que recebem."""

__all__ = [
    "ConfigurationError",
    "ContractViolation",
    "ListExhausted",
    "PermanentError",
    "RepositoryUnavailable",
    "RevarqError",
    "TransientError",
]


class RevarqError(Exception):
    """Base de todos os erros do pipeline."""


class TransientError(RevarqError):
    """Falha temporária que pode dar certo se repetida (rede, rate limit)."""


class PermanentError(RevarqError):
    """Falha de uma unidade de trabalho que não muda se repetida."""


class RepositoryUnavailable(PermanentError):
    """O repositório não existe mais ou não é visível (resposta nula do GitHub)."""


class ContractViolation(RevarqError):
    """Dado que quebra o contrato de dados; a etapa deve abortar."""


class ConfigurationError(RevarqError):
    """Configuração inválida ou ausente."""


class ListExhausted(PermanentError):
    """A lista de candidatos acabou antes de a meta de aceitos por linguagem ser atingida."""
