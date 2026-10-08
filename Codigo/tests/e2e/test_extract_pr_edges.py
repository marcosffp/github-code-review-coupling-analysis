"""``revarq-extract-pr-edges`` de ponta a ponta, com o ``Container`` real e repositórios git reais.

Dois repositórios Python em ``tmp_path`` com PRs sintéticos (os do mundo de ``pr_edge_world``),
nos dois adaptadores de storage. Confere as tabelas, o preenchimento de ``cria_ou_remove_modulo``,
a retomada, a validação e que csv, sqlite, ``jobs=1`` e ``jobs=4`` gravam os mesmos dados (menos
``tempo_ms``, que é medido). Não toca rede nem o GitHub.

Não cobre: GitHub real, repositórios reais e o ``npx`` real (o TypeScript usa o listador de teste).
"""

from pathlib import Path

import pytest

from revarq.adapters.runner.subprocess_runner import SubprocessRunner
from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.vcs.git.git_cli_checkout import GitCliCheckout
from revarq.cli.extract_pr_edges import main
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.validation.pr_edges_consistency import PrEdgesConsistency
from revarq.domain.validation.pr_edges_cover_the_census import PrEdgesCoverTheCensus
from revarq.factories.container import Container, ContainerOverrides
from revarq.factories.storage_factory import StorageFactory
from revarq.ports.last_snapshot_index import LastSnapshot
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository
from tests.fakes.git_repository import needs_git
from tests.fakes.pr_edge_harness import real_extractor
from tests.fakes.pr_edge_world import EXPECTED, PrEdgeWorld, build_pr_edge_world
from tests.fakes.regex_import_lister import RegexImportLister

pytestmark = needs_git

_MEMBER = Member.P5
_NAMES = ("app", "lib")


class _LocalCheckout:
    def __init__(self, roots: dict[RepoId, Path], work: Path) -> None:
        self._roots = roots
        self._git = GitCliCheckout(SubprocessRunner(), work, "git", 60.0)

    def checkout(self, repo: RepoId, sha: Sha) -> Path:
        return self._roots[repo]

    def tracked_files(self, path: Path) -> tuple[str, ...]:
        return self._git.tracked_files(path)


class _Index:
    def last_snapshot(self, repo: RepoId) -> LastSnapshot | None:
        return LastSnapshot(24, Sha("d" * 40))


class _Run:
    def __init__(self, directory: Path, adapter: str, monkeypatch: pytest.MonkeyPatch) -> None:
        directory.mkdir()
        self.config = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        worlds: list[PrEdgeWorld] = []
        for name in _NAMES:
            (directory / name).mkdir()
            worlds.append(build_pr_edge_world(directory / name, name))
        self.worlds = worlds
        extractor, lister = real_extractor(RegexImportLister())
        overrides = ContainerOverrides(
            checkout=_LocalCheckout({w.repo: w.repo_dir for w in worlds}, directory / "work"),
            snapshot_index=_Index(),
            diff_extractor=extractor,
            commit_files=lister,
        )
        monkeypatch.setattr(
            "revarq.cli.common.Container", lambda loaded: Container(loaded, {}, overrides)
        )
        self.backend = StorageFactory().create(adapter, self.config.run.data_dir)
        suffix = _MEMBER.value
        self.backend.writer(REPOS_SCHEMA, suffix).overwrite(
            [repository(w.repo.full_name, member=_MEMBER) for w in worlds]
        )
        self.backend.writer(PULL_REQUESTS_SCHEMA, suffix).overwrite(
            [pr for w in worlds for pr in w.pull_requests]
        )
        self.backend.writer(PULL_REQUEST_FILES_SCHEMA, suffix).overwrite(
            [row for w in worlds for row in w.files]
        )

    def command(self, *options: str) -> int:
        return main(["--config", str(self.config_file), *options])

    def snapshot(self) -> tuple[list[tuple[str, ...]], dict[tuple[str, int], bool | None]]:
        """Dados sem o que muda por execução: tempo, SHAs (e o motivo, que cita SHAs)."""
        edges = self.backend.reader(PR_EDGES_SCHEMA, _MEMBER.value).read_all()
        cells = [
            tuple(
                v for k, v in PR_EDGES_SCHEMA.encode(r).items() if k not in {"tempo_ms", "motivo"}
            )
            for r in edges
        ]
        marks = {
            (pr.repo_id.value, pr.pr_id): pr.creates_or_removes_module
            for pr in self.backend.reader(PULL_REQUESTS_SCHEMA, _MEMBER.value).read_all()
        }
        return sorted(cells), marks


@pytest.fixture(params=["csv", "sqlite"])
def finished(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> _Run:
    run = _Run(tmp_path / "run", request.param, monkeypatch)
    assert run.command() == 1  # o PR 10 de cada repositório falha, e só ele
    return run


def test_every_pull_request_has_a_row_and_only_the_broken_ones_failed(finished: _Run) -> None:
    rows = finished.backend.reader(PR_EDGES_SCHEMA, _MEMBER.value).read_all()

    assert len(rows) == 2 * len(EXPECTED)
    for row in rows:
        assert row.status is EXPECTED[row.pr_id].status
        if row.status.value == "ok":
            assert row.churn_total == EXPECTED[row.pr_id].total


def test_the_module_mark_of_pr_dados_is_filled(finished: _Run) -> None:
    marks = {
        (pr.repo_id.value, pr.pr_id): pr.creates_or_removes_module
        for pr in finished.backend.reader(PULL_REQUESTS_SCHEMA, _MEMBER.value).read_all()
    }

    assert marks[("acme__lib", 8)] is True
    assert marks[("acme__app", 8)] is True
    assert marks[("acme__lib", 1)] is False
    assert marks[("acme__lib", 10)] is None


def test_the_stored_rows_pass_the_two_validation_rules(finished: _Run) -> None:
    loaded = CsvContractLoader(finished.backend).load(_MEMBER, frozenset())

    assert loaded.violations == ()
    assert PrEdgesCoverTheCensus().check(loaded.dataset) == []
    assert PrEdgesConsistency().check(loaded.dataset) == []


def test_running_again_redoes_only_the_failures(finished: _Run) -> None:
    before = finished.snapshot()

    assert finished.command() == 1

    assert finished.snapshot() == before


def test_force_gives_the_same_data(finished: _Run) -> None:
    before = finished.snapshot()

    assert finished.command("--force") == 1

    assert finished.snapshot() == before


def test_both_adapters_and_any_number_of_jobs_give_the_same_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = []
    for name, adapter, jobs in (("a", "csv", "1"), ("b", "sqlite", "1"), ("c", "sqlite", "4")):
        run = _Run(tmp_path / name, adapter, monkeypatch)
        assert run.command("--jobs", jobs) == 1
        results.append(run.snapshot())

    assert results[1] == results[0]
    assert results[2] == results[0]
