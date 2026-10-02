import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import account


def test_login_ending_in_bot_suffix_is_bot() -> None:
    assert BotDetector().is_bot(account("dependabot[bot]"))


def test_bot_suffix_is_case_insensitive() -> None:
    assert BotDetector().is_bot(account("Renovate[BOT]"))


def test_bot_type_is_bot() -> None:
    assert BotDetector().is_bot(account("some-app", bot=True))


def test_extra_login_is_bot_regardless_of_case() -> None:
    detector = BotDetector(extra_logins=["Greenkeeper"])

    assert detector.is_bot(account("GREENKEEPER"))
    assert detector.is_bot(account("greenkeeper"))


def test_extra_login_is_stripped_before_matching() -> None:
    detector = BotDetector(extra_logins=[" renovate\n"])

    assert detector.is_bot(account("renovate"))


def test_regular_account_is_human() -> None:
    detector = BotDetector(extra_logins=["greenkeeper"])

    assert not detector.is_bot(account("alice"))
    assert detector.is_human(account("alice"))


def test_bot_is_not_human() -> None:
    assert not BotDetector().is_human(account("dependabot[bot]"))


def test_bot_marker_in_the_middle_does_not_count() -> None:
    assert not BotDetector().is_bot(account("[bot]alice"))


def test_none_is_neither_bot_nor_human() -> None:
    detector = BotDetector()

    assert not detector.is_bot(None)
    assert not detector.is_human(None)


def test_blank_extra_login_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="extra login"):
        BotDetector(extra_logins=["  "])
