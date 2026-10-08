import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.rules.ai_agent_detector import DEFAULT_AI_AGENT_LOGINS, AiAgentDetector
from tests.fakes.builders import account


@pytest.mark.parametrize("login", DEFAULT_AI_AGENT_LOGINS)
def test_default_logins_are_agents(login: str) -> None:
    assert AiAgentDetector().is_ai_agent(account(login))


def test_comparison_ignores_case() -> None:
    assert AiAgentDetector().is_ai_agent(account("Copilot-SWE-Agent"))


def test_configured_logins_are_added_to_the_defaults() -> None:
    detector = AiAgentDetector(["My-Agent"])

    assert detector.is_ai_agent(account("my-agent"))
    assert detector.is_ai_agent(account("copilot-swe-agent"))


def test_humans_and_ordinary_bots_are_not_agents() -> None:
    detector = AiAgentDetector()

    assert not detector.is_ai_agent(account("alice"))
    assert not detector.is_ai_agent(account("dependabot[bot]", bot=True))


def test_ghost_is_not_an_agent() -> None:
    assert not AiAgentDetector().is_ai_agent(None)


def test_blank_configured_login_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        AiAgentDetector(["  "])


def test_logins_are_exposed_lowercase_for_the_bot_detector() -> None:
    assert AiAgentDetector(["X-Agent"]).logins >= {"x-agent", *DEFAULT_AI_AGENT_LOGINS}
