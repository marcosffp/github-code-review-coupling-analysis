"""O mundo do teste ponta a ponta da medição: git real, PRs falsos e extratores de referência.

Dois repositórios git sintéticos (``acme/pyapp`` e ``acme/tsapp``, a história de
``measurement_steps``) são criados uma vez e clonados para cada execução. A fonte de PRs, a de
releases e a de commits por janela são falsas e apontam para os commits reais. Os extratores são
os de referência dos testes (resolvedores do domínio com listador de imports por regex) no lugar do
grimp e do dependency-cruiser, que não rodam offline.

Não cobre: grimp, dependency-cruiser, Node/TypeScript e o GitHub reais.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from threading import Lock

from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
from revarq.domain.errors import PermanentError
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.extraction import Extraction
from revarq.domain.models.import_edges import OutEdges
from revarq.domain.models.language import Language
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.review_state import ReviewState
from revarq.domain.models.run_metadata import RunEnvironment
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_extraction import SnapshotExtraction, UnresolvedImport
from revarq.domain.models.tag import Tag
from revarq.domain.rules.python_import_resolver import PythonImportResolver
from revarq.domain.rules.ts_import_resolver import TsImportResolver, config_paths
from revarq.factories.container import ContainerOverrides
from revarq.factories.frozen_layout_factory import FrozenLayoutFactory
from revarq.ports.diff_import_extractor import DiffImportExtractor
from tests.e2e.world import FIXED_CODE_HASH, CensusWorld
from tests.fakes.builders import (
    account,
    commit,
    conversation_comment,
    pull_request,
    review,
    review_comment,
)
from tests.fakes.census_github import CensusPullRequestSource, FailingCheckout
from tests.fakes.census_scenario import CensusRepo
from tests.fakes.diff_local_fakes import WorkTreeCheckout
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import FakeReleaseSource, FakeRepositoryInfo
from tests.fakes.fake_snapshot_source import FakeWindowCommitSource
from tests.fakes.git_repository import commit_files, git, init_repository
from tests.fakes.measurement_steps import (
    MERGE_DATES,
    PY_BASE,
    PY_STEPS,
    RELEASE_AFTER,
    TS_BASE,
    TS_STEPS,
    Step,
)
from tests.fakes.pr_edge_harness import real_extractor
from tests.fakes.regex_import_lister import RegexImportLister
from tests.fakes.scenario import NOW, Scenario

__all__ = [
    "PY_REPO",
    "TS_REPO",
    "InjectedFailures",
    "MeasurementWorld",
    "Template",
    "build_measurement_world",
    "build_template",
]

PY_REPO = RepoId("acme", "pyapp")
TS_REPO = RepoId("acme", "tsapp")
_BRANCH = "main"
_LANGUAGES = {PY_REPO: Language.PYTHON, TS_REPO: Language.TYPESCRIPT}
_HISTORY = {PY_REPO: (PY_BASE, PY_STEPS), TS_REPO: (TS_BASE, TS_STEPS)}
_BASE_DATE = RELEASE_AFTER[0][2]
_TS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")


@dataclass(frozen=True, slots=True)
class Template:
    """Os repositórios de origem: ``commits[repo][n]`` é o commit do PR ``n`` (0 = commit base)."""

    origins: Mapping[RepoId, Path]
    commits: Mapping[RepoId, tuple[str, ...]]


def build_template(directory: Path) -> Template:
    """Cria os dois repositórios git em ``directory`` com a história de ``measurement_steps``."""
    origins: dict[RepoId, Path] = {}
    commits: dict[RepoId, tuple[str, ...]] = {}
    for repo, (base, steps) in _HISTORY.items():
        origin = init_repository(directory / repo.name)
        shas = [commit_files(origin, base, "base")]
        shas += [commit_files(origin, step.changes, f"pr {n}") for n, step in enumerate(steps, 1)]
        origins[repo] = origin
        commits[repo] = tuple(shas)
    return Template(origins, commits)


class InjectedFailures:
    """Faz a leitura de um PR falhar: o pedido só dele (pai e merge) e o lote que o contém."""

    def __init__(self) -> None:
        self.poisoned: set[frozenset[str]] = set()

    def hits(self, commits: set[str]) -> bool:
        return any(poison == commits or (poison < commits) for poison in self.poisoned)


class CountingExtractor:
    """Delega ao extrator local ao diff, conta os pedidos e falha sob comando."""

    def __init__(self, inner: DiffImportExtractor, failures: InjectedFailures) -> None:
        self._inner = inner
        self._failures = failures
        self._lock = Lock()
        self.requests: list[frozenset[str]] = []

    def extract(self, repo_dir: Path, commit: str, paths: Sequence[str]) -> Mapping[str, OutEdges]:
        return self.extract_many(repo_dir, {commit: paths})[commit]

    def extract_many(
        self, repo_dir: Path, requests: Mapping[str, Sequence[str]]
    ) -> Mapping[str, Mapping[str, OutEdges]]:
        commits = frozenset(requests)
        with self._lock:
            self.requests.append(commits)
        if self._failures.hits(set(commits)):
            raise PermanentError("injected failure while reading the commits")
        return self._inner.extract_many(repo_dir, requests)


class _ReferenceSnapshotTool:
    """Extração completa de referência de um snapshot, com o registro dos não resolvidos.

    Lê os arquivos do checkout e resolve com os resolvedores do domínio, os mesmos da extração
    local ao diff (assim o gate G6 do teste mede a extração local contra uma referência real
    do repositório, não contra ela mesma).
    """

    def extract(self, root: Path, files: tuple[str, ...]) -> SnapshotExtraction:
        per_file = _out_edges(root, files)
        edges = tuple(edge for out in per_file.values() for edge in out.edges())
        unresolved = tuple(
            UnresolvedImport(path, found.kind, found.example)
            for path, out in per_file.items()
            for found in out.unresolved
        )
        return SnapshotExtraction("reference 1", edges, unresolved)


def _out_edges(root: Path, files: tuple[str, ...]) -> dict[str, OutEdges]:
    result: dict[str, OutEdges] = {}
    python = PythonImportResolver(files)
    for path in (path for path in files if path.endswith(".py")):
        result[path] = python.out_edges(path, (root / path).read_bytes())
    sources = [path for path in files if path.endswith(_TS_SUFFIXES)]
    texts = {path: (root / path).read_text(encoding="utf-8") for path in sources}
    configs = {path: (root / path).read_text(encoding="utf-8") for path in config_paths(files)}
    resolver = TsImportResolver(files, configs)
    imports = RegexImportLister().list_imports(texts)
    for path in sources:
        result[path] = resolver.resolve_all(path, imports[path])
    return result


class _ReferenceDependencyTool:
    """O extrator de dependências da etapa antiga (releases e ΔI), com a mesma referência."""

    def extract(self, root: Path, files: tuple[str, ...]) -> Extraction:
        full = _ReferenceSnapshotTool().extract(root, files)
        return Extraction("reference 1", full.edges, len(full.unresolved or ()))


class _FrozenDetector:
    """Detector de módulos da etapa antiga: o layout congelado do commit, como ``ModuleLayout``."""

    def __init__(self, language: Language) -> None:
        self._language = language

    def detect(self, root: Path, files: tuple[str, ...]) -> ModuleLayout:
        layout = FrozenLayoutFactory().for_language(self._language).build(root, files)
        return ModuleLayout({module.root: module.name for module in layout.modules})


class _Environment:
    def probe(self) -> RunEnvironment:
        return RunEnvironment(FIXED_CODE_HASH, {"python": "3.12.0", "node": "v20.0.0"})


@dataclass(frozen=True, slots=True)
class MeasurementWorld:
    """O que o teste manipula além do ``CensusWorld`` que o ``CensusRun`` recebe."""

    census: CensusWorld
    template: Template
    clones: Mapping[RepoId, Path]
    extractor: CountingExtractor
    failures: InjectedFailures
    window_commits: FakeWindowCommitSource
    pull_requests: Mapping[RepoId, tuple[PullRequest, ...]]


def build_measurement_world(
    template: Template, clones_dir: Path, language: Language
) -> MeasurementWorld:
    """Clona o repositório da ``language`` para ``clones_dir`` e monta as fontes falsas.

    Um integrante tem uma única linguagem, então o mundo de cada execução tem um repositório.
    """
    clones = {
        repo: _clone(origin, clones_dir / repo.name)
        for repo, origin in template.origins.items()
        if _LANGUAGES[repo] is language
    }
    prs = {repo: _pull_requests(repo, template.commits[repo]) for repo in clones}
    tally = InMemorySearchTally()
    source = CensusPullRequestSource(prs, tally)
    checkout = FailingCheckout(WorkTreeCheckout(clones))
    failures = InjectedFailures()
    diff, files = real_extractor(RegexImportLister())
    extractor = CountingExtractor(diff, failures)
    window_commits = FakeWindowCommitSource(
        {repo: _history(template.commits[repo]) for repo in clones}
    )
    base = Scenario().metadata
    overrides = ContainerOverrides(
        clock=FakeClock(NOW),
        info=FakeRepositoryInfo(
            {
                repo: replace(
                    base,
                    repo_id=repo,
                    primary_language=_LANGUAGES[repo].value.capitalize(),
                    default_branch=_BRANCH,
                )
                for repo in clones
            },
            {repo: len(prs[repo]) for repo in clones},
        ),
        releases=FakeReleaseSource({repo: _tags(template.commits[repo]) for repo in clones}),
        pull_requests=source,
        window_commits=window_commits,
        search_tally=tally,
        environment=_Environment(),
        checkout=checkout,
        diff_extractor=extractor,
        commit_files=files,
        extractors=lambda _language: _ReferenceDependencyTool(),
        snapshot_extractors=lambda _language: _ReferenceSnapshotTool(),
        detectors=_FrozenDetector,
    )
    repos = tuple(
        CensusRepo(repo, _LANGUAGES[repo], prs[repo], {}, ModuleLayout({}), (), {})
        for repo in clones
    )
    census = CensusWorld(repos, overrides, source, checkout)
    return MeasurementWorld(census, template, clones, extractor, failures, window_commits, prs)


def _clone(origin: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    git(destination.parent, "clone", "-q", str(origin), destination.name)
    return destination


def _history(commits: tuple[str, ...]) -> list[CommitPoint]:
    points = [CommitPoint(Sha(commits[0]), _BASE_DATE - timedelta(hours=1))]
    points += [CommitPoint(Sha(commits[n]), MERGE_DATES[n]) for n in MERGE_DATES]
    return points


def _tags(commits: tuple[str, ...]) -> list[Tag]:
    return [Tag(name, Sha(commits[after]), date) for name, after, date in RELEASE_AFTER]


def _pull_requests(repo: RepoId, commits: tuple[str, ...]) -> tuple[PullRequest, ...]:
    steps = _HISTORY[repo][1]
    return tuple(_pull_request(n, step, commits) for n, step in enumerate(steps, start=1))


def _pull_request(number: int, step: Step, commits: tuple[str, ...]) -> PullRequest:
    merged = MERGE_DATES[number]
    created = merged - timedelta(days=3)
    reviewer = f"reviewer-{number % 3 + 1}"
    author = account(f"dev-{number % 3 + 1}")
    at = merged - timedelta(days=1)
    parent = Sha(commits[number - 1])
    return pull_request(
        number=number,
        title=f"change {number}",
        author=author,
        created_at=created,
        merged_at=merged,
        base_branch=_BRANCH,
        merge_commit_sha=Sha(commits[number]),
        parent_sha=parent,
        parent_shas=(parent,),
        merge_commit_subject=f"Merge pull request #{number}",
        files=step.files,
        changed_files=len(step.files),
        additions=sum(file.additions for file in step.files),
        deletions=sum(file.deletions for file in step.files),
        commit_count=1,
        id=f"PR_{number}",
        author_association="MEMBER",
        merged_by="maintainer",
        commits=(commit(created + timedelta(hours=1), "1", author.login),),
        reviews=(
            review(
                reviewer,
                at,
                "looks good",
                id=f"R_{number}_1",
                state=ReviewState.APPROVED,
                commit_sha=Sha(f"{0x5000 + number:040x}"),
                author_association="MEMBER",
            ),
        ),
        review_comments=(
            review_comment(
                reviewer,
                step.files[0].path,
                at,
                "why this?",
                id=f"C_{number}_1",
                line=1,
                thread_id=f"T_{number}_1",
                review_id=f"R_{number}_1",
            ),
        ),
        conversation_comments=(conversation_comment(reviewer, at, "thanks", id=f"I_{number}_1"),),
    )
