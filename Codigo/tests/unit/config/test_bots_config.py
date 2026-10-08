import pytest

from revarq.domain.errors import ConfigurationError
from tests.fakes.bots_config_builders import build_bots_config


def test_keeps_the_extra_logins() -> None:
    assert build_bots_config("acme-bot", "ci-user").extra_logins == ("acme-bot", "ci-user")


def test_no_extra_logins_is_valid() -> None:
    assert build_bots_config().extra_logins == ()


@pytest.mark.parametrize("login", ["", "   ", " bot", "bot ", "a b"])
def test_invalid_login_is_reported(login: str) -> None:
    with pytest.raises(ConfigurationError, match=r"bots\.extra_logins"):
        build_bots_config(login)


def test_ai_agent_logins_are_validated_like_the_extra_logins() -> None:
    with pytest.raises(ConfigurationError, match=r"bots\.ai_agent_logins\[1\]"):
        build_bots_config(ai_agent_logins=("agent-a", "AGENT-A"))
    with pytest.raises(ConfigurationError, match=r"bots\.ai_agent_logins entries"):
        build_bots_config(ai_agent_logins=("a b",))


def test_duplicate_login_names_its_position() -> None:
    with pytest.raises(ConfigurationError, match=r"bots\.extra_logins\[2\]"):
        build_bots_config("a-bot", "b-bot", "A-Bot")
