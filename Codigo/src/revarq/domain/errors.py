"""Erros do pipeline, classificados pelo tratamento que recebem."""

from datetime import datetime

__all__ = [
    "ConfigurationError",
    "ContractViolation",
    "FailFastAbort",
    "NetworkUnreachable",
    "PermanentError",
    "RepositoryUnavailable",
    "RevarqError",
    "TokenUnavailable",
    "TransientError",
]


class RevarqError(Exception):
    """Base de todos os erros do pipeline."""


class TransientError(RevarqError):
    """Falha temporária que pode dar certo se repetida (rede, rate limit)."""


class NetworkUnreachable(TransientError):
    """Não há conexão com o servidor (DNS, recusa, rede fora do ar, computador dormindo).

    Diferente de um erro do servidor: enquanto a máquina estiver sem rede nenhum pedido pode dar
    certo, então o cliente espera a rede voltar em vez de falhar unidade após unidade.
    """


class PermanentError(RevarqError):
    """Falha de uma unidade de trabalho que não muda se repetida."""


class RepositoryUnavailable(PermanentError):
    """O repositório não existe mais ou não é visível (resposta nula do GitHub)."""


class ContractViolation(RevarqError):
    """Dado que quebra o contrato de dados; a etapa deve abortar."""


class ConfigurationError(RevarqError):
    """Configuração inválida ou ausente."""


class FailFastAbort(RevarqError):
    """O fail-fast interrompeu a etapa: o mesmo defeito técnico se repete (seção 8.1).

    Não é transitório nem permanente de uma unidade: derruba a etapa inteira, para que o
    defeito de código seja corrigido antes de gastar mais cota. A retomada é idempotente.
    """


class TokenUnavailable(RevarqError):
    """O token da pista desta thread não pode atender agora; o pedido NÃO foi feito.

    Não é erro do candidato nem transitório de rede: o trabalhador devolve a unidade à fila (outro
    trabalhador a assume, sem repetir o que já foi gravado) e fica parado até ``ready_at``. Com
    ``permanent``, o token foi desabilitado (credencial recusada) e não volta. ``ready_at`` é um
    instante UTC, ou ``None`` se a API não informou quando a cota volta. ``after_request`` diz que o
    limite veio de uma resposta ao pedido desta unidade (e não de um orçamento já conhecido).
    """

    def __init__(
        self,
        token_id: str,
        reason: str,
        ready_at: datetime | None = None,
        *,
        permanent: bool = False,
        after_request: bool = False,
    ) -> None:
        super().__init__(f"token {token_id} unavailable: {reason}")
        self.after_request = after_request
        self.token_id = token_id
        self.reason = reason
        self.ready_at = ready_at
        self.permanent = permanent
