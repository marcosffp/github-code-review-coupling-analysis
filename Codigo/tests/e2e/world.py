"""Vários repositórios Python montados a partir do ``Scenario`` padrão, só com fakes."""

from dataclasses import dataclass, replace
from pathlib import Path

from revarq.adapters.github.graphql.in_memory_search_tally import InMemorySearchTally
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.language import Language
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.run_metadata import RunEnvironment
from revarq.domain.models.sha import Sha
from revarq.factories.container import ContainerOverrides
from tests.fakes.census_github import CensusPullRequestSource, FailingCheckout
from tests.fakes.census_scenario import CensusRepo, census_repos
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import (
    FakePullRequestSource,
    FakeReleaseSource,
    FakeRepositoryInfo,
    FakeRepositorySearch,
)
from tests.fakes.fake_local_code import FakeCheckout, FakeExtractor, FakeLayoutDetector
from tests.fakes.scenario import NOW, Scenario

__all__ = [
    "FIXED_CODE_HASH",
    "CensusWorld",
    "World",
    "build_census_world",
    "build_world",
]

FIXED_CODE_HASH = "c0de" * 10

_OWNER = "acme"
_NAMES = ("widgets", "gadgets", "gizmos", "doodads", "thingies", "whatsits")
_DEFAULT_COUNT = 3
_THIN_MODULES = 2
_MERGED_PRS_24M = 200


class _FixedEnvironment:
    """Ambiente fixo: os testes não dependem do git nem do Node da máquina."""

    def probe(self) -> RunEnvironment:
        return RunEnvironment(FIXED_CODE_HASH, {"python": "3.12.0", "node": "v20.0.0"})


@dataclass(frozen=True, slots=True)
class World:
    """Os repositórios do mundo e as peças que o ``Container`` recebe no lugar das reais."""

    repos: tuple[RepoId, ...]
    scenario: Scenario
    overrides: ContainerOverrides


def build_world(count: int = _DEFAULT_COUNT, thin: frozenset[str] = frozenset()) -> World:
    """O repositório do ``Scenario`` e mais ``count - 1`` cópias dele, com outro nome.

    Os repositórios de ``thin`` (por nome) têm só dois módulos de produção e reprovam em C11.
    """
    base = Scenario()
    repos = (base.repo_id, *(RepoId(_OWNER, name) for name in _NAMES if name != "widgets"))
    repos = repos[:count]
    layouts: dict[Path, ModuleLayout] = {}
    edges: dict[Path, tuple[FileEdge, ...]] = {}
    files: dict[tuple[RepoId, Sha], tuple[str, ...]] = {}
    for repo in repos:
        for sha, sha_edges in base.edges_by_sha.items():
            root = Path(f"/fake/{repo}/{sha}")
            layouts[root] = _layout_of(base, repo, thin)
            edges[root] = sha_edges
            files[(repo, sha)] = _tracked_files(base, sha)
    tally = InMemorySearchTally()
    extractor = FakeExtractor(edges)
    detector = FakeLayoutDetector(layouts)
    overrides = ContainerOverrides(
        clock=FakeClock(NOW),
        search=FakeRepositorySearch({Language.PYTHON: repos}),
        info=FakeRepositoryInfo(
            {repo: replace(base.metadata, repo_id=repo) for repo in repos},
            dict.fromkeys(repos, _MERGED_PRS_24M),
        ),
        releases=FakeReleaseSource(dict.fromkeys(repos, base.tags)),
        pull_requests=FakePullRequestSource(dict.fromkeys(repos, base.pull_requests), tally),
        search_tally=tally,
        environment=_FixedEnvironment(),
        checkout=FakeCheckout(files),
        extractors=lambda _language: extractor,
        detectors=lambda _language: detector,
    )
    return World(repos, base, overrides)


@dataclass(frozen=True, slots=True)
class CensusWorld:
    """Três repositórios (Python e TypeScript) com os casos que o piloto filtrava ou errava."""

    repos: tuple[CensusRepo, ...]
    overrides: ContainerOverrides
    source: CensusPullRequestSource
    checkout: FailingCheckout

    @property
    def repo_ids(self) -> tuple[RepoId, ...]:
        return tuple(repo.repo_id for repo in self.repos)

    def repo(self, name: str) -> CensusRepo:
        return next(repo for repo in self.repos if repo.repo_id.name == name)


def build_census_world(*, leave_truncated: bool = False, rendezvous: int = 0) -> CensusWorld:
    """O mundo do censo; ``rendezvous`` > 1 faz as primeiras buscas esperarem umas às outras."""
    base = Scenario()
    repos = census_repos(leave_truncated=leave_truncated)
    layouts: dict[Path, ModuleLayout] = {}
    edges: dict[Path, tuple[FileEdge, ...]] = {}
    files: dict[tuple[RepoId, Sha], tuple[str, ...]] = {}
    for repo in repos:
        for sha, sha_edges in repo.edges_by_sha.items():
            root = Path(f"/fake/{repo.repo_id}/{sha}")
            layouts[root] = repo.layout
            edges[root] = sha_edges
            files[(repo.repo_id, sha)] = repo.tracked_files
    tally = InMemorySearchTally()
    source = CensusPullRequestSource(
        {repo.repo_id: repo.pull_requests for repo in repos}, tally, rendezvous=rendezvous
    )
    checkout = FailingCheckout(FakeCheckout(files))
    extractor = FakeExtractor(edges)
    detector = FakeLayoutDetector(layouts)
    overrides = ContainerOverrides(
        clock=FakeClock(NOW),
        search=FakeRepositorySearch(
            {
                language: tuple(r.repo_id for r in repos if r.language is language)
                for language in Language
            }
        ),
        info=FakeRepositoryInfo(
            {
                repo.repo_id: replace(
                    base.metadata,
                    repo_id=repo.repo_id,
                    primary_language=repo.language.value.capitalize(),
                )
                for repo in repos
            },
            {repo.repo_id: len(repo.merged_into_default) for repo in repos},
        ),
        releases=FakeReleaseSource(dict.fromkeys((r.repo_id for r in repos), base.tags)),
        pull_requests=source,
        search_tally=tally,
        environment=_FixedEnvironment(),
        checkout=checkout,
        extractors=lambda _language: extractor,
        detectors=lambda _language: detector,
    )
    return CensusWorld(repos, overrides, source, checkout)


def _tracked_files(base: Scenario, sha: Sha) -> tuple[str, ...]:
    path = base.checkout.checkout(base.repo_id, sha)
    return base.checkout.tracked_files(path)


def _layout_of(base: Scenario, repo: RepoId, thin: frozenset[str]) -> ModuleLayout:
    if repo.name not in thin:
        return base.layout
    return ModuleLayout(dict(list(base.layout.roots.items())[:_THIN_MODULES]))
