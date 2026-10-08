"""Repositório Python completo e válido, com os fakes preenchidos, para os testes de etapa.

O cenário padrão passa em C1 a C10. Cada parâmetro quebra um critério:

- ``language``: C1; ``has_build_manifest``: C2; ``stars`` e ``merged_pr_total``: C3;
- ``last_commit_days_ago`` e ``merged_prs_24m``: C4; ``stable_tags``: C5;
- ``reviewers``: C6; ``unreviewed_prs``: C7; ``bot_prs``: C8; ``window_counts``: C9.

``window_counts`` são os PRs elegíveis de cada janela. ``bot_prs`` e ``unreviewed_prs`` somam PRs
inelegíveis nas janelas, sem tirar os elegíveis, então cada quebra reprova só o seu critério. A
exceção é ``stable_tags=5``: com 5 releases sobram 4 janelas, e o C9 reprova junto com o C5.

O C10 não tem parâmetro: todo PR devolvido pelo GitHub como integrado tem ``merged_at``, então
a razão é 1.0 por construção.

O cenário traz ainda um PR só de testes na W1, um PR integrado exatamente em R0 (fora da W1,
que é aberta em R0) e outros fora das janelas.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from itertools import cycle
from pathlib import Path
from typing import Any, Literal

from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.language import Language
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.sha import Sha
from revarq.domain.models.tag import Tag
from tests.fakes.builders import (
    account,
    changed_file,
    commit,
    conversation_comment,
    pull_request,
    review,
    review_comment,
)
from tests.fakes.fake_github import (
    FakePullRequestSource,
    FakeReleaseSource,
    FakeRepositoryInfo,
    FakeRepositorySearch,
)
from tests.fakes.fake_local_code import FakeCheckout, FakeExtractor, FakeLayoutDetector

__all__ = ["BRANCH", "MODULES", "NOW", "WINDOWS", "Scenario"]

BRANCH = "main"
NOW = datetime(2024, 7, 1, tzinfo=UTC)
WINDOWS = 5
MODULES = ("api", "cli", "core", "db", "utils")

_FIRST_RELEASE = datetime(2023, 1, 1, 12, tzinfo=UTC)
_RELEASE_SPACING = timedelta(days=60)
_SLOT_OFFSET = timedelta(days=2)
_SLOT_SPACING = timedelta(days=1)
# Posições 0..56 ficam entre R(w-1)+2d e R(w-1)+58d, antes de R(w).
_WINDOW_CAPACITY = (_RELEASE_SPACING - _SLOT_OFFSET) // _SLOT_SPACING - 1
_OUTSIDE_WINDOWS = (
    (0, timedelta(days=-10)),
    (0, timedelta(0)),
    (WINDOWS, timedelta(days=10)),
    (WINDOWS, timedelta(days=20)),
)
_AUTHORS = ("dev-ana", "dev-bia", "dev-caio")
# texto difícil de propósito: vírgula, aspas, quebra de linha e emoji passam pelos dois adaptadores
_REVIEW_TEXT = 'looks good, but "mind the edge case"\nthanks \U0001f600'
_COMMENT_TEXT = 'why not use a set here?\r\nsee: "a, b"'

_BOT_AUTHOR = "dependabot[bot]"
_BOT_REVIEWER = "github-actions[bot]"
_PRE_RELEASES = ("v0.9.0-rc1", "v1.6.0-beta.1", "v2.0.0-alpha", "v2.0.0-rc2")
_BASE_EDGES = (
    FileEdge("widgets/api/main.py", "widgets/core/main.py"),
    FileEdge("widgets/db/main.py", "widgets/core/main.py"),
    FileEdge("widgets/cli/main.py", "widgets/api/main.py"),
    FileEdge("widgets/cli/main.py", "widgets/utils/main.py"),
    FileEdge("widgets/api/main.py", "widgets/utils/main.py"),
)
_MERGE_EXTRA_EDGE = FileEdge("widgets/db/main.py", "widgets/utils/main.py")

type _Kind = Literal["eligible", "bot", "unreviewed", "tests_only"]


def _release_date(position: int) -> datetime:
    return _FIRST_RELEASE + _RELEASE_SPACING * position


def _sha(base: int, number: int) -> Sha:
    return Sha(f"{base + number:040x}")


def _tags(stable_tags: int) -> list[Tag]:
    stable = [Tag(f"v1.{n}.0", _sha(0x1000, n), _release_date(n)) for n in range(stable_tags)]
    pre = [
        Tag(name, _sha(0x4000, n), _release_date(stable_tags) + timedelta(days=n + 1))
        for n, name in enumerate(_PRE_RELEASES)
    ]
    return [*pre, *stable]


def _kinds_per_window(
    window_counts: Sequence[int], bot_prs: int, unreviewed_prs: int
) -> list[list[_Kind]]:
    """Os tipos de PR de cada janela: elegíveis, os extras espalhados e o PR só de testes."""
    kinds: list[list[_Kind]] = [["eligible"] * count for count in window_counts]
    for n in range(bot_prs):
        kinds[n % WINDOWS].append("bot")
    for n in range(unreviewed_prs):
        kinds[n % WINDOWS].append("unreviewed")
    kinds[0].append("tests_only")
    return kinds


def _require_valid(
    window_counts: Sequence[int], bot_prs: int, unreviewed_prs: int, reviewers: int
) -> None:
    if len(window_counts) != WINDOWS:
        raise ValueError(f"scenario needs {WINDOWS} window counts, got {len(window_counts)}")
    if min(window_counts) < 0 or bot_prs < 0 or unreviewed_prs < 0 or reviewers < 1:
        raise ValueError("scenario counts must not be negative and needs at least 1 reviewer")
    for window, kinds in enumerate(_kinds_per_window(window_counts, bot_prs, unreviewed_prs), 1):
        if len(kinds) > _WINDOW_CAPACITY:
            raise ValueError(f"scenario window W{window} holds at most {_WINDOW_CAPACITY} PRs")


def _changed_files(number: int, kind: _Kind) -> tuple[ChangedFile, ...]:
    module = MODULES[number % len(MODULES)]
    test_file = changed_file(f"tests/test_{module}.py", 8, 0)
    if kind == "tests_only":
        return (test_file,)
    return (changed_file(f"widgets/{module}/main.py", 12, 3), test_file)


def _reviewed(
    number: int, reviewer: Account, files: Sequence[ChangedFile], at: datetime
) -> dict[str, Any]:
    return {
        "reviews": (
            review(
                reviewer.login,
                at,
                _REVIEW_TEXT,
                id=f"R_{number}_1",
                state=ReviewState.APPROVED,
                commit_sha=_sha(0x5000, number),
                author_association="MEMBER",
            ),
            review(
                _BOT_REVIEWER,
                at,
                "automated checks passed",
                id=f"R_{number}_2",
                state=ReviewState.COMMENTED,
            ),
        ),
        "review_comments": (
            review_comment(
                reviewer.login,
                files[0].path,
                at,
                _COMMENT_TEXT,
                id=f"C_{number}_1",
                line=3,
                thread_id=f"T_{number}_1",
                review_id=f"R_{number}_1",
            ),
        ),
        "conversation_comments": (
            conversation_comment(reviewer.login, at, _COMMENT_TEXT, id=f"I_{number}_1"),
        ),
    }


def _unreviewed(number: int, author: Account, at: datetime) -> dict[str, Any]:
    return {
        "reviews": (
            review(
                _BOT_REVIEWER,
                at,
                "automated checks passed",
                id=f"R_{number}_1",
                state=ReviewState.COMMENTED,
            ),
        ),
        "conversation_comments": (
            conversation_comment(author.login, at, "thanks", id=f"I_{number}_1"),
        ),
    }


def _build_pr(number: int, moment: datetime, kind: _Kind, reviewer: Account | None) -> PullRequest:
    bot = kind == "bot"
    author = account(_BOT_AUTHOR, bot=True) if bot else account(_AUTHORS[number % len(_AUTHORS)])
    files = _changed_files(number, kind)
    at = moment - timedelta(days=1)
    discussion = (
        _unreviewed(number, author, at)
        if reviewer is None
        else _reviewed(number, reviewer, files, at)
    )
    first = moment - timedelta(days=2) + timedelta(hours=1)
    return pull_request(
        number=number,
        title=f"change {number}",
        author=author,
        created_at=moment - timedelta(days=2),
        merged_at=moment,
        base_branch=BRANCH,
        merge_commit_sha=_sha(0x2000, number),
        parent_sha=_sha(0x3000, number),
        files=files,
        commits=(commit(first, "1", author.login), commit(first + timedelta(hours=1), "2")),
        **discussion,
    )


def _pull_requests(
    humans: Sequence[Account], window_counts: Sequence[int], bot_prs: int, unreviewed_prs: int
) -> list[PullRequest]:
    entries: list[tuple[datetime, _Kind]] = [
        (_release_date(window - 1) + _SLOT_OFFSET + _SLOT_SPACING * position, kind)
        for window, kinds in enumerate(_kinds_per_window(window_counts, bot_prs, unreviewed_prs), 1)
        for position, kind in enumerate(kinds)
    ]
    entries += [
        (_release_date(release) + offset, "eligible") for release, offset in _OUTSIDE_WINDOWS
    ]
    rotation = cycle(humans)
    return [
        _build_pr(number, moment, kind, None if kind == "unreviewed" else next(rotation))
        for number, (moment, kind) in enumerate(sorted(entries), 1)
    ]


def _file_list() -> list[str]:
    files = ["README.md"]
    for module in MODULES:
        files += [
            f"widgets/{module}/__init__.py",
            f"widgets/{module}/main.py",
            f"tests/test_{module}.py",
        ]
    return files


def _edges_by_sha(
    tags: Sequence[Tag], prs: Sequence[PullRequest]
) -> dict[Sha, tuple[FileEdge, ...]]:
    edges: dict[Sha, tuple[FileEdge, ...]] = {tag.commit_sha: _BASE_EDGES for tag in tags}
    for pr in prs:
        if pr.parent_sha is not None:
            edges[pr.parent_sha] = _BASE_EDGES
        if pr.merge_commit_sha is not None:
            edges[pr.merge_commit_sha] = (*_BASE_EDGES, _MERGE_EXTRA_EDGE)
    return edges


class Scenario:
    """Um repositório com tags, PRs, arquivos, arestas e módulos; os fakes nascem sem chamadas."""

    def __init__(  # noqa: PLR0913 - um parâmetro por critério que se quer quebrar
        self,
        *,
        language: str = "Python",
        has_build_manifest: bool = True,
        stars: int = 5000,
        last_commit_days_ago: int = 10,
        merged_prs_24m: int = 200,
        merged_pr_total: int = 2000,
        stable_tags: int = 6,
        reviewers: int = 6,
        unreviewed_prs: int = 0,
        bot_prs: int = 4,
        window_counts: Sequence[int] = (6, 6, 6, 6, 6),
    ) -> None:
        _require_valid(window_counts, bot_prs, unreviewed_prs, reviewers)
        self.repo_id = RepoId("acme", "widgets")
        self.now = NOW
        self.branch = BRANCH
        self.tags = _tags(stable_tags)
        self.metadata = RepositoryMetadata(
            repo_id=self.repo_id,
            primary_language=language,
            stars=stars,
            merged_pr_total=merged_pr_total,
            last_commit_at=NOW - timedelta(days=last_commit_days_ago),
            default_branch=BRANCH,
            has_build_manifest=has_build_manifest,
            description="Widget toolkit",
            topics=("widgets", "toolkit"),
        )
        humans = [account(f"reviewer-{n}") for n in range(1, reviewers + 1)]
        self.pull_requests = _pull_requests(humans, window_counts, bot_prs, unreviewed_prs)
        self.layout = ModuleLayout({f"widgets/{module}": module for module in MODULES})
        self.edges_by_sha = _edges_by_sha(self.tags, self.pull_requests)
        self._fill_fakes(merged_prs_24m)

    def _fill_fakes(self, merged_prs_24m: int) -> None:
        repo = self.repo_id
        self.search = FakeRepositorySearch({Language.PYTHON: [repo]})
        self.info = FakeRepositoryInfo({repo: self.metadata}, {repo: merged_prs_24m})
        self.releases = FakeReleaseSource({repo: self.tags})
        self.pr_source = FakePullRequestSource({repo: self.pull_requests})
        self.checkout = FakeCheckout({(repo, sha): _file_list() for sha in self.edges_by_sha})
        roots = {sha: Path(f"/fake/{repo}/{sha}") for sha in self.edges_by_sha}
        self.extractor = FakeExtractor(
            {roots[sha]: edges for sha, edges in self.edges_by_sha.items()}
        )
        self.detector = FakeLayoutDetector(dict.fromkeys(roots.values(), self.layout))
