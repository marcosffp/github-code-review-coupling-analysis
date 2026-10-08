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
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import (
    FakePullRequestSource,
    FakeReleaseSource,
    FakeRepositoryInfo,
    FakeRepositorySearch,
)
from tests.fakes.fake_local_code import FakeCheckout, FakeExtractor, FakeLayoutDetector
from tests.fakes.scenario import NOW, Scenario

__all__ = ["FIXED_CODE_HASH", "World", "build_world"]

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


def _tracked_files(base: Scenario, sha: Sha) -> tuple[str, ...]:
    path = base.checkout.checkout(base.repo_id, sha)
    return base.checkout.tracked_files(path)


def _layout_of(base: Scenario, repo: RepoId, thin: frozenset[str]) -> ModuleLayout:
    if repo.name not in thin:
        return base.layout
    return ModuleLayout(dict(list(base.layout.roots.items())[:_THIN_MODULES]))
