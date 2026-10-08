"""Identifica contas de agentes de IA (D2 do protocolo: marcar, não descartar)."""

from collections.abc import Iterable

from revarq.domain.models.account import Account
from revarq.domain.models.invariants import require_non_blank

__all__ = ["DEFAULT_AI_AGENT_LOGINS", "AiAgentDetector"]

# Logins públicos conhecidos de agentes que abrem PRs sozinhos. A lista é curta de propósito:
# o que faltar entra em ``[bots] ai_agent_logins``. Comparação sem diferenciar maiúsculas.
DEFAULT_AI_AGENT_LOGINS: tuple[str, ...] = (
    "copilot-swe-agent",
    "devin-ai-integration[bot]",
    "chatgpt-codex-connector[bot]",
)


class AiAgentDetector:
    """Marca contas de agente de IA pela lista padrão somada à configurada.

    Um agente de IA também deve ser tratado como bot nas métricas de revisão; para isso o
    ``BotDetector`` da composição recebe os mesmos logins (veja ``Container``).
    """

    def __init__(self, extra_logins: Iterable[str] = ()) -> None:
        logins = tuple(login.strip() for login in extra_logins)
        for login in logins:
            require_non_blank(login, "ai agent login")
        self._logins = frozenset(login.lower() for login in (*DEFAULT_AI_AGENT_LOGINS, *logins))

    @property
    def logins(self) -> frozenset[str]:
        return self._logins

    def is_ai_agent(self, account: Account | None) -> bool:
        return account is not None and account.login.lower() in self._logins
