from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
from revarq.application.pull_request_archive import ArchivingPullRequestSource
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE
from revarq.domain.study.calendar import STUDY_CALENDAR
from tests.fakes.builders import (
    account,
    changed_file,
    commit,
    conversation_comment,
    pull_request,
    review,
    review_comment,
)
from tests.fakes.fake_github import FakePullRequestSource, FakeRepositoryInfo
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_collection_qc_store import InMemoryCollectionQcStore
from tests.fakes.in_memory_pull_request_store import InMemoryPullRequestStore

_REPO = RepoId("acme", "widgets")
_START = datetime(2023, 6, 30, 23, 59, 59, tzinfo=UTC)
_END = datetime(2026, 10, 23, 23, 59, 59, tzinfo=UTC)
_METADATA = RepositoryMetadata(
    repo_id=_REPO,
    primary_language="Python",
    stars=100,
    merged_pr_total=3,
    last_commit_at=datetime(2026, 10, 1, tzinfo=UTC),
    default_branch="main",
)


def _full_pr(number: int, **overrides: object) -> PullRequest:
    at = datetime(2024, 1, 2, 3, tzinfo=UTC)
    return pull_request(
        number=number,
        files=(changed_file("pkg/a.py"), changed_file("tests/test_a.py")),
        reviews=(review("bob", at, "ok", state=ReviewState.APPROVED),),
        review_comments=(review_comment("bob", "pkg/a.py", at, "nit"),),
        conversation_comments=(conversation_comment("carol", at, "thanks"),),
        commits=(commit(at, "c", "alice"),),
        **overrides,
    )


def _archive(
    prs: list[PullRequest],
    *,
    window_of: Callable[[datetime], int | None] | None = None,
    store: InMemoryPullRequestStore | None = None,
) -> tuple[
    ArchivingPullRequestSource, InMemoryPullRequestStore, InMemoryCollectionQcStore, FakeRunLogger
]:
    tally = InMemorySearchTally()
    store = store or InMemoryPullRequestStore()
    qc = InMemoryCollectionQcStore()
    logger = FakeRunLogger()
    source = ArchivingPullRequestSource(
        FakePullRequestSource({_REPO: prs}, tally),
        store=store,
        info=FakeRepositoryInfo({_REPO: _METADATA}, {_REPO: len(prs)}),
        member=Member.P3,
        bots=BotDetector(),
        ai_agents=AiAgentDetector(),
        type_classifier=PullRequestTypeClassifier(DEFAULT_PR_TYPE_TABLE),
        logger=logger,
        tally=tally,
        qc_store=qc,
        window_of=window_of,
    )
    return source, store, qc, logger


def test_every_fetched_pr_is_stored_with_all_of_its_detail_rows() -> None:
    source, store, _, _ = _archive([_full_pr(1), _full_pr(2)])

    prs = source.merged_between(_REPO, "main", _START, _END)

    assert [pr.number for pr in prs] == [1, 2]
    bundle = store.bundles[(_REPO, 1)]
    assert [f.path for f in bundle.files] == ["pkg/a.py", "tests/test_a.py"]
    assert len(bundle.reviews) == 1
    assert bundle.reviews[0].state is ReviewState.APPROVED
    assert bundle.reviews[0].submitted_at == datetime(2024, 1, 2, 3, tzinfo=UTC)
    assert len(bundle.inline_comments) == 1
    assert len(bundle.conversation_comments) == 1
    assert len(bundle.commits) == 1
    assert bundle.pull_request.created_at == datetime(2024, 1, 1, tzinfo=UTC)
    assert bundle.pull_request.merged_at == datetime(2024, 1, 3, tzinfo=UTC)


def test_the_archive_needs_neither_a_release_nor_a_checkout() -> None:
    source, store, _, _ = _archive([_full_pr(1)])

    source.merged_between(_REPO, "main", _START, _END)

    record = store.bundles[(_REPO, 1)].pull_request
    assert record.window is None
    assert record.touched_modules == ()
    assert record.total_modules == 0
    assert record.production_files == 1


def test_bots_and_unreviewed_prs_are_kept_and_marked() -> None:
    bot = _full_pr(2, author=account("dependabot[bot]", bot=True))
    unreviewed = pull_request(number=3, files=(changed_file("pkg/a.py"),))
    source, store, _, _ = _archive([bot, unreviewed])

    source.merged_between(_REPO, "main", _START, _END)

    assert store.bundles[(_REPO, 2)].pull_request.author_is_bot
    assert not store.bundles[(_REPO, 3)].pull_request.had_human_review


def test_archiving_twice_does_not_duplicate_anything() -> None:
    source, store, _, _ = _archive([_full_pr(1)])

    source.merged_between(_REPO, "main", _START, _END)
    source.merged_between(_REPO, "main", _START, _END)

    assert len(store.bundles) == 1
    assert store.saved_order == [1, 1]
    assert len(store.bundles[(_REPO, 1)].reviews) == 1


def test_a_pr_that_cannot_become_a_row_is_logged_and_the_rest_are_kept() -> None:
    broken = _full_pr(2, parent_sha=None, parent_shas=())
    source, store, _, logger = _archive([_full_pr(1), broken, _full_pr(3)])

    source.merged_between(_REPO, "main", _START, _END)

    assert sorted(number for _, number in store.bundles) == [1, 3]
    assert len(logger.failures) == 1
    assert "PR #2" in logger.failures[0][1]


def _merged(number: int, year: int, month: int, day: int) -> PullRequest:
    return _full_pr(
        number,
        created_at=datetime(year, month, day, tzinfo=UTC) - timedelta(days=1),
        merged_at=datetime(year, month, day, tzinfo=UTC),
    )


def test_the_fixed_window_follows_the_v13_calendar() -> None:
    prs = [_merged(1, 2023, 7, 1), _merged(2, 2023, 9, 29), _merged(3, 2026, 10, 1)]
    source, store, _, _ = _archive(prs, window_of=STUDY_CALENDAR.window_of)

    source.merged_between(_REPO, "main", _START, _END)

    windows = {n: store.bundles[(_REPO, n)].pull_request.fixed_window for n in (1, 2, 3)}
    # [início, fim): 29/09 abre a janela 2; 01/10/2026 cai no resto de 41 dias
    assert windows == {1: 1, 2: 2, 3: None}


def test_the_quality_row_matches_stored_prs_against_the_searches() -> None:
    source, _, qc, _ = _archive([_full_pr(1), _full_pr(2)])

    source.merged_between(_REPO, "main", _START, _END)

    (row,) = qc.read_all()
    assert (row.stored_prs, row.search_sum) == (2, 2)
    assert row.ok


def test_a_resumed_call_with_known_prs_does_not_overwrite_the_quality_row() -> None:
    source, store, qc, _ = _archive([_full_pr(1), _full_pr(2)])
    source.merged_between(_REPO, "main", _START, _END)

    source.merged_between(_REPO, "main", _START, _END, known=[1, 2])

    (row,) = qc.read_all()
    assert row.stored_prs == 2
    assert len(store.bundles) == 2


def test_sha_of_the_merge_commit_is_kept() -> None:
    source, store, _, _ = _archive([_full_pr(1)])

    source.merged_between(_REPO, "main", _START, _END)

    assert store.bundles[(_REPO, 1)].pull_request.merge_commit_sha == Sha("a" * 40)
