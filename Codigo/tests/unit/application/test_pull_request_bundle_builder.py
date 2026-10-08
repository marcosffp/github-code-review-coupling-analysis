from datetime import UTC, datetime

import pytest

from revarq.application.pull_request_bundle_builder import build_pull_request_bundle
from revarq.application.pull_request_record_builder import build_pull_request_record
from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account, AccountKind
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.conversation_comment import ConversationComment
from revarq.domain.models.file_status import FileStatus
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.pull_request_bundle import PullRequestBundle
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.review_activity.review_activity import measure_review_activity
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.file_classification import ExclusionReason
from revarq.domain.rules.production_files import production_files_for
from tests.fakes.builders import account, changed_file, commit, pull_request

_REPO = RepoId("acme", "widgets")
_LAYOUT = ModuleLayout({"pkg/api": "api", "pkg/core": "core"})
_AT = datetime(2024, 1, 2, 3, tzinfo=UTC)
_BOTS = BotDetector()
_CLASSIFIER = production_files_for(Language.PYTHON)


def _bundle(pr: PullRequest) -> PullRequestBundle:
    activity = measure_review_activity(pr, _BOTS, _CLASSIFIER)
    record = build_pull_request_record(
        pr,
        _REPO,
        Member.P1,
        WindowIndex(1),
        activity,
        PullRequestType.FIX,
        _LAYOUT,
        _CLASSIFIER,
        False,
        bots=_BOTS,
        ai_agents=AiAgentDetector(),
        default_branch="main",
    )
    return build_pull_request_bundle(record, pr, _LAYOUT, Language.PYTHON, _BOTS)


def test_the_bundle_carries_the_record_and_belongs_to_it() -> None:
    bundle = _bundle(pull_request(number=7))

    assert bundle.pull_request.pr_id == 7
    assert (bundle.files, bundle.reviews, bundle.inline_comments) == ((), (), ())


def test_files_are_classified_and_production_files_get_their_module() -> None:
    pr = pull_request(
        number=7,
        files=(
            changed_file("pkg/core/a.py", 5, 1),
            changed_file("tests/test_a.py", 2, 0),
            ChangedFile("pkg/api/new.py", 1, 0, FileStatus.RENAMED, "pkg/api/old.py"),
            changed_file("README.md"),
        ),
    )

    files = {f.path: f for f in _bundle(pr).files}

    core = files["pkg/core/a.py"]
    assert (core.is_production, core.module, core.exclusion_reason) == (True, "core", None)
    assert (core.additions, core.deletions) == (5, 1)
    test = files["tests/test_a.py"]
    assert (test.is_production, test.module) == (False, None)
    assert test.exclusion_reason is ExclusionReason.TEST
    renamed = files["pkg/api/new.py"]
    assert (renamed.status, renamed.previous_path, renamed.module) == (
        FileStatus.RENAMED,
        "pkg/api/old.py",
        "api",
    )
    assert files["README.md"].exclusion_reason is ExclusionReason.DOCUMENTATION


def test_reviews_keep_the_text_state_commit_and_author_kind() -> None:
    pr = pull_request(
        number=7,
        reviews=(
            Review(
                account("bob"),
                _AT,
                body='Please, rename: "x"\nthanks',
                id="R_1",
                state=ReviewState.CHANGES_REQUESTED,
                commit_sha=Sha("c" * 40),
                author_association="MEMBER",
            ),
            Review(account("ALICE"), _AT, body="", id="R_2"),
            Review(account("ci[bot]", bot=True), _AT, body="ok", id="R_3"),
            Review(None, _AT, body="gone", id="R_4"),
        ),
    )

    reviews = {r.review_id: r for r in _bundle(pr).reviews}

    bob = reviews["R_1"]
    assert bob.body == 'Please, rename: "x"\nthanks'
    assert (bob.state, bob.commit_sha, bob.author_association) == (
        ReviewState.CHANGES_REQUESTED,
        Sha("c" * 40),
        "MEMBER",
    )
    assert (bob.author_is_bot, bob.author_is_pr_author) == (False, False)
    assert reviews["R_2"].author_is_pr_author is True
    assert (reviews["R_3"].author_is_bot, reviews["R_3"].author_kind) == (True, AccountKind.BOT)
    ghost = reviews["R_4"]
    assert (ghost.author_login, ghost.author_kind, ghost.author_is_bot) == (
        "ghost",
        AccountKind.UNKNOWN,
        False,
    )


def test_inline_comments_keep_the_thread_state() -> None:
    pr = pull_request(
        number=7,
        review_comments=(
            ReviewComment(
                account("bob"),
                "pkg/core/a.py",
                _AT,
                body="why?",
                id="C_1",
                line=12,
                thread_id="T_1",
                review_id="R_1",
                in_reply_to="C_0",
                outdated=True,
                resolved=True,
                resolved_by="carol",
            ),
        ),
    )

    (comment,) = _bundle(pr).inline_comments

    assert (comment.comment_id, comment.body, comment.path, comment.line) == (
        "C_1",
        "why?",
        "pkg/core/a.py",
        12,
    )
    assert (comment.thread_id, comment.review_id, comment.in_reply_to) == ("T_1", "R_1", "C_0")
    assert (comment.outdated, comment.resolved, comment.resolved_by) == (True, True, "carol")


def test_conversation_comments_keep_the_text() -> None:
    pr = pull_request(
        number=7,
        conversation_comments=(
            ConversationComment(account("bob"), _AT, body="LGTM \U0001f600", id="I_1"),
        ),
    )

    (comment,) = _bundle(pr).conversation_comments

    assert (comment.comment_id, comment.body) == ("I_1", "LGTM \U0001f600")


def test_commits_are_numbered_in_the_order_given() -> None:
    pr = pull_request(number=7, commits=(commit(_AT, "1"), commit(_AT, "2")))

    commits = _bundle(pr).commits

    assert [(c.position, c.sha) for c in commits] == [(1, Sha("1" * 40)), (2, Sha("2" * 40))]


def test_rows_without_a_source_id_get_a_stable_synthetic_one() -> None:
    pr = pull_request(
        number=7,
        reviews=(Review(account("bob"), _AT), Review(account("carol"), _AT)),
        review_comments=(ReviewComment(account("bob"), "pkg/core/a.py", _AT),),
        conversation_comments=(ConversationComment(account("bob"), _AT),),
    )

    first, second = _bundle(pr), _bundle(pr)

    assert first == second
    assert [r.review_id for r in first.reviews] == ["7:review:1", "7:review:2"]
    assert first.inline_comments[0].comment_id == "7:inline:1"
    assert first.conversation_comments[0].comment_id == "7:conversation:1"


def test_the_human_non_author_comment_rows_add_up_to_the_record_count() -> None:
    pr = pull_request(
        number=7,
        review_comments=(
            ReviewComment(account("bob"), "pkg/core/a.py", _AT, id="C_1"),
            ReviewComment(account("alice"), "pkg/core/a.py", _AT, id="C_2"),
            ReviewComment(account("ci[bot]", bot=True), "pkg/core/a.py", _AT, id="C_3"),
            ReviewComment(None, "pkg/core/a.py", _AT, id="C_4"),
        ),
        conversation_comments=(
            ConversationComment(account("carol"), _AT, id="I_1"),
            ConversationComment(account("ALICE"), _AT, id="I_2"),
            ConversationComment(Account("octo", kind=AccountKind.ORGANIZATION), _AT, id="I_3"),
        ),
    )

    bundle = _bundle(pr)

    counted = sum(row.counts_as_human_comment for row in bundle.inline_comments)
    counted += sum(row.counts_as_human_comment for row in bundle.conversation_comments)
    assert counted == bundle.pull_request.comment_count == 3


def test_duplicate_ids_are_a_contract_violation() -> None:
    pr = pull_request(
        number=7,
        conversation_comments=(
            ConversationComment(account("bob"), _AT, id="I_1"),
            ConversationComment(account("carol"), _AT, id="I_1"),
        ),
    )

    with pytest.raises(ContractViolation, match="I_1"):
        _bundle(pr)
