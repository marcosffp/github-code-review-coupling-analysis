from datetime import UTC, datetime

from revarq.application.eligibility_chain import eligibility_chain
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from tests.fakes.builders import account, changed_file, pull_request, review

_AT = datetime(2024, 1, 2, tzinfo=UTC)


def _chain() -> PullRequestEligibility:
    return eligibility_chain("main", BotDetector(), production_files_for(Language.PYTHON))


def _eligible(**overrides: object) -> PullRequest:
    fields: dict[str, object] = {
        "reviews": (review("bob", _AT),),
        "files": (changed_file("pkg/mod.py"),),
    }
    return pull_request(**{**fields, **overrides})


def test_accepts_a_pull_request_that_passes_every_rule() -> None:
    assert _chain().is_eligible(_eligible()) is True


def test_rejects_a_pull_request_not_merged_into_the_branch_first() -> None:
    pr = _eligible(base_branch="dev", author=account("x[bot]", bot=True), files=())

    assert _chain().first_rejection(pr) == "not_merged_into_default_branch"


def test_rejects_a_bot_author_before_the_reviewer_rule() -> None:
    pr = _eligible(author=account("ci", bot=True), reviews=(), files=())

    assert _chain().first_rejection(pr) == "bot_author"


def test_rejects_a_pull_request_without_human_reviewer_before_production_code() -> None:
    pr = _eligible(reviews=(), files=())

    assert _chain().first_rejection(pr) == "no_human_reviewer"


def test_rejects_a_pull_request_that_only_touches_tests() -> None:
    pr = _eligible(files=(changed_file("tests/test_mod.py"),))

    assert _chain().first_rejection(pr) == "no_production_code"
