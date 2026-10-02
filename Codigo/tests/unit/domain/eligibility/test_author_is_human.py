from revarq.domain.eligibility.author_is_human import AuthorIsHuman
from revarq.domain.rules.bot_detector import BotDetector
from tests.fakes.builders import account, pull_request

_RULE = AuthorIsHuman(BotDetector())


def test_reason() -> None:
    assert _RULE.reason == "bot_author"


def test_accepts_human_author() -> None:
    assert _RULE.accepts(pull_request(author=account("alice")))


def test_rejects_bot_author() -> None:
    assert not _RULE.accepts(pull_request(author=account("dependabot[bot]")))


def test_rejects_bot_typed_author() -> None:
    assert not _RULE.accepts(pull_request(author=account("some-app", bot=True)))


def test_rejects_ghost_author() -> None:
    assert not _RULE.accepts(pull_request(author=None))
