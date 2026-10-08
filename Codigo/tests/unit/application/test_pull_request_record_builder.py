from datetime import UTC, datetime

import pytest

from revarq.application.pull_request_record_builder import build_pull_request_record
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.review_activity.review_activity import ReviewActivity
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from tests.fakes.builders import account, changed_file, pull_request

_REPO = RepoId("acme", "widgets")
_LAYOUT = ModuleLayout({"pkg/api": "api", "pkg/core": "core", "pkg/db": "db"})
_ACTIVITY = ReviewActivity(
    reviewer_count=2,
    comment_count=5,
    iteration_count=3,
    merge_time_hours=48.0,
    changed_files=3,
    production_files=2,
    discussed_files=1,
    changed_lines=40,
)


def _build(in_delta_sample: bool = False, **overrides: object) -> PullRequestRecord:
    pr = pull_request(
        number=7,
        files=(
            changed_file("pkg/core/a.py"),
            changed_file("pkg/api/b.py"),
            changed_file("tests/test_a.py"),
        ),
        **overrides,
    )
    return build_pull_request_record(
        pr,
        _REPO,
        Member.P3,
        WindowIndex(2),
        _ACTIVITY,
        PullRequestType.FIX,
        _LAYOUT,
        production_files_for(Language.PYTHON),
        in_delta_sample,
        bots=BotDetector(),
        ai_agents=AiAgentDetector(),
    )


def test_copies_the_identity_and_pull_request_fields() -> None:
    record = _build()

    assert record.repo_id == _REPO
    assert record.pr_id == 7
    assert record.member is Member.P3
    assert record.window == WindowIndex(2)
    assert record.created_at == datetime(2024, 1, 1, tzinfo=UTC)
    assert record.merged_at == datetime(2024, 1, 3, tzinfo=UTC)
    assert record.merge_commit_sha == Sha("a" * 40)
    assert record.parent_sha == Sha("b" * 40)
    assert record.pr_type is PullRequestType.FIX


def test_human_author_without_flags() -> None:
    record = _build()

    assert record.author_login == "alice"
    assert (record.author_is_bot, record.author_is_ai_agent) == (False, False)


def test_bot_author_is_flagged_not_dropped() -> None:
    record = _build(author=account("dependabot[bot]", bot=True))

    assert record.author_login == "dependabot[bot]"
    assert (record.author_is_bot, record.author_is_ai_agent) == (True, False)


def test_ai_agent_author_is_flagged() -> None:
    record = _build(author=account("copilot-swe-agent"))

    assert record.author_is_ai_agent is True


def test_ghost_author_is_recorded_as_ghost() -> None:
    record = _build(author=None)

    assert record.author_login == "ghost"
    assert (record.author_is_bot, record.author_is_ai_agent) == (False, False)


def test_had_human_review_follows_the_human_reviewer_count() -> None:
    assert _build().had_human_review is True
    unreviewed = ReviewActivity(
        reviewer_count=0,
        comment_count=0,
        iteration_count=0,
        merge_time_hours=1.0,
        changed_files=3,
        production_files=2,
        discussed_files=0,
        changed_lines=40,
    )
    pr = pull_request(number=8, files=(changed_file("pkg/core/a.py"),))

    record = build_pull_request_record(
        pr,
        _REPO,
        Member.P3,
        WindowIndex(2),
        unreviewed,
        PullRequestType.FIX,
        _LAYOUT,
        production_files_for(Language.PYTHON),
        False,
        bots=BotDetector(),
        ai_agents=AiAgentDetector(),
    )

    assert record.had_human_review is False


def test_copies_the_review_activity() -> None:
    record = _build()

    assert record.reviewer_count == 2
    assert record.comment_count == 5
    assert record.iteration_count == 3
    assert record.merge_time_hours == 48.0
    assert record.changed_files == 3
    assert record.production_files == 2
    assert record.discussed_files == 1
    assert record.changed_lines == 40


def test_touched_modules_come_from_the_layout_and_ignore_tests() -> None:
    record = _build()

    assert record.touched_modules == ("api", "core")
    assert record.touched_module_count == 2
    assert record.total_modules == 3


def test_marks_the_delta_sample() -> None:
    assert _build(in_delta_sample=True).in_delta_sample is True
    assert _build().in_delta_sample is False


def test_an_unmerged_pull_request_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="PR 7"):
        _build(merged_at=None)


def test_a_pull_request_without_merge_shas_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation, match="PR 7"):
        _build(parent_sha=None)
