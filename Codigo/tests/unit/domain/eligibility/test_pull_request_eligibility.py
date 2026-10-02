from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.models.pull_request import PullRequest
from tests.fakes.builders import pull_request


class _StubRule:
    def __init__(self, reason: str, accepts: bool) -> None:
        self.reason = reason
        self._accepts = accepts
        self.calls = 0

    def accepts(self, pr: PullRequest) -> bool:
        self.calls += 1
        return self._accepts


def test_all_rules_accepting_gives_no_rejection() -> None:
    chain = PullRequestEligibility([_StubRule("a", True), _StubRule("b", True)])

    assert chain.first_rejection(pull_request()) is None
    assert chain.is_eligible(pull_request())


def test_empty_chain_accepts_everything() -> None:
    assert PullRequestEligibility([]).is_eligible(pull_request())


def test_stops_at_the_first_rejecting_rule() -> None:
    first = _StubRule("first", False)
    second = _StubRule("second", False)
    chain = PullRequestEligibility([_StubRule("ok", True), first, second])

    assert chain.first_rejection(pull_request()) == "first"
    assert first.calls == 1
    assert second.calls == 0


def test_is_eligible_is_false_when_a_rule_rejects() -> None:
    chain = PullRequestEligibility([_StubRule("no", False)])

    assert not chain.is_eligible(pull_request())


def test_rules_are_snapshotted_at_construction() -> None:
    rules = [_StubRule("a", True)]
    chain = PullRequestEligibility(rules)
    rules.append(_StubRule("late", False))

    assert chain.is_eligible(pull_request())
