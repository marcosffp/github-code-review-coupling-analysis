"""Repositórios com os casos que o piloto errava, para provar que a coleta é um censo.

Cada ``CensusRepo`` traz os PRs que o GitHub falso guarda, um por "tipo" de caso:

- ``normal``: revisado por humanos;
- ``bot`` e ``ai_agent``: autores que o piloto descartava;
- ``unreviewed``: ninguém revisou (o piloto exigia um revisor humano);
- ``stacked``: PR de uma pilha, religado ao branch padrão antes do merge;
- ``feature_base``: integrado numa branch de feature, **não** no padrão (fora do censo);
- ``large``: 120 arquivos (a conexão ``files`` tem 2 páginas);
- ``ghost``: autor de conta apagada;
- ``truncated``: mais de 100 comentários inline e de conversa (a fonte pagina e completa);
- ``own_comments``: o autor responde aos revisores (nunca entra no DR);
- ``hard_text``: corpos com vírgula, aspas, quebras de linha, emoji e espaços nas pontas;
- ``unmerged``: PR fechado sem integrar (não faz parte do "integrado").

Todos os PRs integrados no padrão caem dentro das janelas das releases, então o número que o
GitHub falso guarda é exatamente o número que a coleta tem de gravar.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import cycle

from revarq.domain.models.account import Account
from revarq.domain.models.changed_file import ChangedFile
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.language import Language
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review import Review
from revarq.domain.models.review_comment import ReviewComment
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
from tests.fakes.scenario import BRANCH, MODULES, WINDOWS, Scenario

__all__ = [
    "AI_AGENT_LOGIN",
    "BOT_LOGIN",
    "FEATURE_BRANCH",
    "HARD_TEXTS",
    "LARGE_FILE_COUNT",
    "OWN_COMMENTS_COUNTED",
    "OWN_COMMENTS_PRODUCTION_FILES",
    "TRUNCATED_CONVERSATION",
    "TRUNCATED_INLINE",
    "CensusRepo",
    "census_repos",
]

AI_AGENT_LOGIN = "copilot-swe-agent"
BOT_LOGIN = "dependabot[bot]"
FEATURE_BRANCH = "feature/stack-1"
LARGE_FILE_COUNT = 120
TRUNCATED_INLINE = 130
TRUNCATED_CONVERSATION = 105
OWN_COMMENTS_PRODUCTION_FILES = 2
OWN_COMMENTS_COUNTED = 3
"""Comentários do PR ``own_comments`` que contam no DR: 2 inline e 1 de conversa do revisor."""

# Corpos que quebram um CSV ingênuo ou um truncamento: nada pode mudar um byte.
HARD_TEXTS: tuple[str, ...] = (
    'why, "exactly"?\r\nsee line 2\n\U0001f600 ção',
    "  leading and trailing spaces  \t",
    '=SUM(A1:A2)\t@cmd,"; DROP TABLE x;--',
    "ends with newlines\r\n\r\n",
    "lone\rcarriage\rreturns and \u2028 separator",
    "```py\nprint('hi, there')\n```",
    "x" * 70_000 + ',"\n',
    "",
    "日本語のコメント, \u200b zero width",
)

_AUTHORS = ("dev-ana", "dev-bia", "dev-caio")
_HUMANS = tuple(f"reviewer-{n}" for n in range(1, 7))
_BASE_KINDS: tuple[str, ...] = (
    *("normal",) * 14,
    "bot",
    "ai_agent",
    "unreviewed",
    "stacked",
    "feature_base",
    "large",
    "ghost",
    "truncated",
    "own_comments",
    "hard_text",
    "unmerged",
)
_KINDS_BY_REPO: dict[str, tuple[str, ...]] = {
    "widgets": _BASE_KINDS,
    "gadgets": (*_BASE_KINDS, "bot", "bot", "normal", "normal"),
    "gizmos": (*_BASE_KINDS, "unreviewed", "ghost"),
    "sprockets": (*_BASE_KINDS, "bot", "unreviewed"),
}
_LANGUAGE_BY_REPO = {
    "widgets": Language.PYTHON,
    "gadgets": Language.PYTHON,
    "gizmos": Language.PYTHON,
    "sprockets": Language.TYPESCRIPT,
}
_SOURCE = {Language.PYTHON: ("widgets", ".py"), Language.TYPESCRIPT: ("src", ".ts")}
_OTHER_PARENT_OFFSET = 0x6000


@dataclass(frozen=True, slots=True)
class CensusRepo:
    """Um repositório: os PRs do GitHub falso, o layout, os arquivos e as arestas por commit."""

    repo_id: RepoId
    language: Language
    pull_requests: tuple[PullRequest, ...]
    kinds: dict[int, str]
    layout: ModuleLayout
    tracked_files: tuple[str, ...]
    edges_by_sha: dict[Sha, tuple[FileEdge, ...]]

    @property
    def merged_into_default(self) -> frozenset[int]:
        """O que o GitHub falso guarda como integrado no branch padrão (a verdade do teste)."""
        return frozenset(
            pr.number
            for pr in self.pull_requests
            if pr.merged_at is not None and pr.base_branch == BRANCH
        )

    def numbers_of(self, kind: str) -> tuple[int, ...]:
        return tuple(sorted(number for number, found in self.kinds.items() if found == kind))

    def pull_request(self, number: int) -> PullRequest:
        return next(pr for pr in self.pull_requests if pr.number == number)


def census_repos(*, leave_truncated: bool = False) -> tuple[CensusRepo, ...]:
    """Os quatro repositórios do mundo do censo (três Python e um TypeScript).

    Com ``leave_truncated``, o PR ``truncated`` sai marcado como truncado (a paginação de
    continuação falhou), o caso que o controle de qualidade tem de reprovar.
    """
    releases = _stable_releases(Scenario().tags)
    return tuple(
        _repo(name, kinds, releases, leave_truncated) for name, kinds in _KINDS_BY_REPO.items()
    )


def _stable_releases(tags: Sequence[Tag]) -> list[datetime]:
    return sorted(tag.committed_at for tag in tags if tag.name.startswith("v1."))


def _repo(
    name: str, kinds: tuple[str, ...], releases: list[datetime], leave_truncated: bool
) -> CensusRepo:
    language = _LANGUAGE_BY_REPO[name]
    root, extension = _SOURCE[language]
    layout = ModuleLayout({f"{root}/{module}": module for module in MODULES})
    builder = _Builder(language, root, extension, leave_truncated)
    placed = _placed(kinds, releases)
    prs = [builder.build(number, moment, kind) for number, (moment, kind) in enumerate(placed, 1)]
    kind_of = {number: kind for number, (_, kind) in enumerate(placed, 1)}
    return CensusRepo(
        repo_id=RepoId("acme", name),
        language=language,
        pull_requests=tuple(prs),
        kinds=kind_of,
        layout=layout,
        tracked_files=_tracked_files(root, extension),
        edges_by_sha=_edges_by_sha(root, extension, releases_and_prs=prs),
    )


def _placed(kinds: tuple[str, ...], releases: list[datetime]) -> list[tuple[datetime, str]]:
    """Distribui os tipos pelas janelas e ordena por data de integração."""
    entries = [
        (
            releases[index % WINDOWS]
            + timedelta(days=2 + index // WINDOWS * 3, hours=index % WINDOWS),
            kind,
        )
        for index, kind in enumerate(kinds)
    ]
    return sorted(entries)


def _sha(base: int, number: int) -> Sha:
    return Sha(f"{base + number:040x}")


def _tracked_files(root: str, extension: str) -> tuple[str, ...]:
    files = ["README.md"]
    for module in MODULES:
        files += [f"{root}/{module}/main{extension}", f"tests/{module}_test{extension}"]
    return tuple(files)


def _edges_by_sha(
    root: str, extension: str, *, releases_and_prs: Sequence[PullRequest]
) -> dict[Sha, tuple[FileEdge, ...]]:
    def edge(source: str, target: str) -> FileEdge:
        return FileEdge(f"{root}/{source}/main{extension}", f"{root}/{target}/main{extension}")

    base = (
        edge("api", "core"),
        edge("db", "core"),
        edge("cli", "api"),
        edge("cli", "utils"),
        edge("api", "utils"),
    )
    merged = (*base, edge("db", "utils"))
    edges: dict[Sha, tuple[FileEdge, ...]] = {tag.commit_sha: base for tag in Scenario().tags}
    for pr in releases_and_prs:
        if pr.parent_sha is not None:
            edges[pr.parent_sha] = base
        if pr.merge_commit_sha is not None:
            edges[pr.merge_commit_sha] = merged
    return edges


class _Builder:
    """Monta um PR de cada tipo; o contador de humanos gira só entre os PRs revisados."""

    def __init__(self, language: Language, root: str, extension: str, leave_truncated: bool):
        self._root = root
        self._extension = extension
        self._leave_truncated = leave_truncated
        self._reviewers = cycle(_HUMANS)
        self._language = language

    def build(self, number: int, moment: datetime, kind: str) -> PullRequest:
        author = self._author(number, kind)
        files = self._files(number, kind)
        base_fields = self._base(number, moment, kind, author, files)
        discussion = _DISCUSSIONS[kind](self, number, moment - timedelta(days=1), author, files)
        return pull_request(**base_fields, **discussion)

    def _author(self, number: int, kind: str) -> Account | None:
        if kind == "bot":
            return account(BOT_LOGIN, bot=True)
        if kind == "ai_agent":
            return account(AI_AGENT_LOGIN)
        if kind == "ghost":
            return None
        if kind == "own_comments":
            return account(_AUTHORS[0])
        return account(_AUTHORS[number % len(_AUTHORS)])

    def _path(self, module: str, name: str = "main") -> str:
        return f"{self._root}/{module}/{name}{self._extension}"

    def _files(self, number: int, kind: str) -> tuple[ChangedFile, ...]:
        module = MODULES[number % len(MODULES)]
        test_file = changed_file(f"tests/{module}_test{self._extension}", 8, 0)
        if kind == "large":
            generated = (
                changed_file(self._path(MODULES[index % len(MODULES)], f"part_{index}"), 2, 1)
                for index in range(LARGE_FILE_COUNT)
            )
            return tuple(generated)
        if kind == "own_comments":
            return (
                changed_file(self._path("api"), 10, 2),
                changed_file(self._path("core"), 5, 1),
                test_file,
            )
        return (changed_file(self._path(module), 12, 3), test_file)

    def _base(
        self,
        number: int,
        moment: datetime,
        kind: str,
        author: Account | None,
        files: tuple[ChangedFile, ...],
    ) -> dict[str, object]:
        merged = kind != "unmerged"
        parent = _sha(0x3000, number)
        fields: dict[str, object] = {
            "number": number,
            "title": f"{kind} change {number}",
            "author": author,
            "created_at": moment - timedelta(days=2),
            "merged_at": moment if merged else None,
            "base_branch": FEATURE_BRANCH if kind == "feature_base" else BRANCH,
            "merge_commit_sha": _sha(0x2000, number) if merged else None,
            "parent_sha": parent if merged else None,
            "parent_shas": (parent, _sha(_OTHER_PARENT_OFFSET, number)) if merged else (),
            "merge_commit_subject": f"Merge pull request #{number} from acme/{kind}",
            "files": files,
            "changed_files": len(files),
            "additions": sum(file.additions for file in files),
            "deletions": sum(file.deletions for file in files),
            "commit_count": 2,
            "id": f"PR_{number}",
            "author_association": "MEMBER",
            "merged_by": "maintainer" if merged else None,
            "commits": self._commits(moment, author),
            "truncated": kind == "truncated" and self._leave_truncated,
        }
        return fields

    def _commits(self, moment: datetime, author: Account | None) -> tuple[object, ...]:
        login = None if author is None else author.login
        first = moment - timedelta(days=2) + timedelta(hours=1)
        return (commit(first, "1", login), commit(first + timedelta(hours=1), "2"))

    # --- discussões ---------------------------------------------------------------------------

    def reviewed(
        self,
        number: int,
        at: datetime,
        author: Account | None,
        files: tuple[ChangedFile, ...],
    ) -> dict[str, object]:
        reviewer = next(self._reviewers)
        return {
            "reviews": (_approval(number, 1, reviewer, at, "looks good, thanks"),),
            "review_comments": (
                _inline(number, 1, reviewer, files[0].path, at, "why not a set here?"),
            ),
            "conversation_comments": (
                conversation_comment(reviewer, at, "please add a test", id=f"I_{number}_1"),
            ),
        }

    def unreviewed(
        self, number: int, at: datetime, author: Account | None, files: tuple[ChangedFile, ...]
    ) -> dict[str, object]:
        talk = conversation_comment(
            None if author is None else author.login, at, "thanks", id=f"I_{number}_1"
        )
        return {"conversation_comments": (talk,)}

    def automated(
        self, number: int, at: datetime, author: Account | None, files: tuple[ChangedFile, ...]
    ) -> dict[str, object]:
        checks = review("github-actions[bot]", at, "checks passed", id=f"R_{number}_1")
        return {"reviews": (checks,)}

    def truncated(
        self, number: int, at: datetime, author: Account | None, files: tuple[ChangedFile, ...]
    ) -> dict[str, object]:
        inline = tuple(
            _inline(number, index, _HUMANS[index % 3], files[0].path, at, f"inline {index}")
            for index in range(1, TRUNCATED_INLINE + 1)
        )
        talk = tuple(
            conversation_comment(
                _HUMANS[index % 3], at, f"conversation {index}", id=f"I_{number}_{index}"
            )
            for index in range(1, TRUNCATED_CONVERSATION + 1)
        )
        return {
            "reviews": (_approval(number, 1, _HUMANS[0], at, "ok"),),
            "review_comments": inline,
            "conversation_comments": talk,
        }

    def own_comments(
        self, number: int, at: datetime, author: Account | None, files: tuple[ChangedFile, ...]
    ) -> dict[str, object]:
        """Revisor: 2 inline + 1 conversa (contam). Resto: autor, bot e conta apagada."""
        assert author is not None
        api, core = files[0].path, files[1].path
        reviewer = account(_HUMANS[0])
        mine = account(author.login.upper())  # mesmo login, outra caixa: continua sendo o autor
        return {
            "reviews": (_approval(number, 1, reviewer, at, "needs work"),),
            "review_comments": (
                _inline(number, 1, reviewer, api, at, "extract this"),
                _inline(number, 2, reviewer, core, at, "and this"),
                _inline(number, 3, author, api, at, "done, pushed"),
                _inline(number, 4, author, core, at, "fixed too"),
                _inline(number, 5, mine, api, at, "see my reply"),
                _inline(number, 6, account("github-actions[bot]", bot=True), api, at, "lint"),
                _inline(number, 7, None, core, at, "from a deleted account"),
            ),
            "conversation_comments": (
                conversation_comment(reviewer.login, at, "overall fine", id=f"I_{number}_1"),
                conversation_comment(author.login, at, "thanks for the review", id=f"I_{number}_2"),
                conversation_comment(mine.login, at, "ping", id=f"I_{number}_3"),
                conversation_comment(None, at, "ghost note", id=f"I_{number}_4"),
            ),
        }

    def hard_text(
        self, number: int, at: datetime, author: Account | None, files: tuple[ChangedFile, ...]
    ) -> dict[str, object]:
        reviewer = account(_HUMANS[1])
        texts = HARD_TEXTS
        return {
            "reviews": tuple(
                _approval(number, index, reviewer, at, text)
                for index, text in enumerate(texts, start=1)
            ),
            "review_comments": tuple(
                _inline(number, index, reviewer, files[0].path, at, text)
                for index, text in enumerate(texts, start=1)
            ),
            "conversation_comments": tuple(
                conversation_comment(reviewer.login, at, text, id=f"I_{number}_{index}")
                for index, text in enumerate(texts, start=1)
            ),
        }


_DISCUSSIONS = {
    "normal": _Builder.reviewed,
    "stacked": _Builder.reviewed,
    "feature_base": _Builder.reviewed,
    "large": _Builder.reviewed,
    "ghost": _Builder.reviewed,
    "unmerged": _Builder.reviewed,
    "ai_agent": _Builder.reviewed,
    "bot": _Builder.automated,
    "unreviewed": _Builder.unreviewed,
    "truncated": _Builder.truncated,
    "own_comments": _Builder.own_comments,
    "hard_text": _Builder.hard_text,
}


def _approval(number: int, index: int, who: Account | str, at: datetime, body: str) -> Review:
    login = who if isinstance(who, str) else who.login
    return review(
        login,
        at,
        body,
        id=f"R_{number}_{index}",
        state=ReviewState.APPROVED,
        commit_sha=_sha(0x5000, number),
        author_association="MEMBER",
    )


def _inline(  # noqa: PLR0913, PLR0917 - os campos de um comentário inline
    number: int, index: int, who: Account | str | None, path: str, at: datetime, body: str
) -> ReviewComment:
    login = who.login if isinstance(who, Account) else who
    return review_comment(
        login,
        path,
        at,
        body,
        id=f"C_{number}_{index}",
        line=3,
        thread_id=f"T_{number}_{index}",
        review_id=f"R_{number}_1",
    )
