"""``revarq-validate-diff-local`` de ponta a ponta, com o ``Container`` real e git real.

Dois repositórios Python em ``tmp_path`` com PRs sintéticos (os de ``pr_edge_world``, sem o PR de
pai ausente), nos dois adaptadores de storage. A extração completa é a de referência dos testes
(todos os arquivos do commit, resolvedores do domínio) no lugar do grimp e do dependency-cruiser,
que o teste não roda. Confere as tabelas, o resumo, a retomada, o gate e que csv, sqlite,
``jobs=1`` e ``jobs=4`` gravam os mesmos dados. Não toca rede nem o GitHub.

Não cobre: grimp e dependency-cruiser reais, clones reais do GitHub (``GitCliCheckout`` com clone
parcial) e a rede.
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.adapters.storage.schemas.modules import MODULES_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.cli.validate_diff_local import main
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.member import Member
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.validation.diff_local_gate import DiffLocalGate
from revarq.factories.container import Container, ContainerOverrides
from revarq.factories.storage_factory import StorageFactory
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import repository
from tests.fakes.diff_local_fakes import EdgeTransform, ReferenceSnapshotExtractor, WorkTreeCheckout
from tests.fakes.diff_local_harness import edge_rows_of, layout_of
from tests.fakes.git_repository import needs_git
from tests.fakes.pr_edge_harness import real_extractor
from tests.fakes.pr_edge_world import PrEdgeWorld, build_pr_edge_world
from tests.fakes.regex_import_lister import RegexImportLister

pytestmark = needs_git

_MEMBER = Member.P5
_NAMES = ("app", "lib")
_PER_REPO = 8  # os PRs 1 a 8 medem; o 9 só mexe em teste e o 10 (pai ausente) fica de fora


def _blind(_commit: str, _edges: set[FileEdge]) -> set[FileEdge]:
    return set()


class _Run:
    def __init__(
        self,
        directory: Path,
        adapter: str,
        transform: EdgeTransform | None = None,
    ) -> None:
        directory.mkdir()
        self.config = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        worlds: list[PrEdgeWorld] = []
        for name in _NAMES:
            (directory / name).mkdir()
            worlds.append(build_pr_edge_world(directory / name, name))
        extractor, lister = real_extractor(RegexImportLister())
        self._overrides = ContainerOverrides(
            checkout=WorkTreeCheckout({w.repo: w.repo_dir for w in worlds}),
            snapshot_extractors=self._extractors(transform),
            diff_extractor=extractor,
            commit_files=lister,
        )
        self.backend = StorageFactory().create(adapter, self.config.run.data_dir)
        self._store(worlds)

    @staticmethod
    def _extractors(
        transform: EdgeTransform | None,
    ) -> Callable[[object], ReferenceSnapshotExtractor]:
        return lambda _language: ReferenceSnapshotExtractor(RegexImportLister(), transform)

    def _store(self, worlds: list[PrEdgeWorld]) -> None:
        suffix = _MEMBER.value
        usable = {pr.pr_id for w in worlds for pr in w.pull_requests if pr.pr_id <= _PER_REPO + 1}
        self.backend.writer(REPOS_SCHEMA, suffix).overwrite(
            [repository(w.repo.full_name, member=_MEMBER) for w in worlds]
        )
        self.backend.writer(PULL_REQUESTS_SCHEMA, suffix).overwrite(
            [pr for w in worlds for pr in w.pull_requests if pr.pr_id in usable]
        )
        self.backend.writer(PULL_REQUEST_FILES_SCHEMA, suffix).overwrite(
            [row for w in worlds for row in w.files if row.pr_id in usable]
        )
        self.backend.writer(PR_EDGES_SCHEMA, suffix).overwrite(
            [row for w in worlds for row in edge_rows_of(w) if row.pr_id in usable]
        )
        self.backend.writer(MODULES_SCHEMA, suffix).overwrite(
            [
                ModuleRecord(w.repo, module.name, module.root, 1, module.rule)
                for w in worlds
                for module in layout_of(w).modules
            ]
        )

    def command(self, *options: str) -> int:
        """Roda o comando com o ``Container`` desta execução (e só durante o comando)."""
        overrides = self._overrides
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(
                "revarq.cli.common.Container", lambda loaded: Container(loaded, {}, overrides)
            )
            return main(["--config", str(self.config_file), *options])

    def rows(self) -> list[list[str]]:
        rows = self.backend.reader(DIFF_LOCAL_SCHEMA, _MEMBER.value).read_all()
        return sorted(list(DIFF_LOCAL_SCHEMA.encode(row).values()) for row in rows)

    def summary(self) -> str:
        path = self.config.run.data_dir / "validacao" / f"diff_local_resumo_{_MEMBER.value}.csv"
        return path.read_text(encoding="utf-8")

    def violations(self) -> list[str]:
        loaded = CsvContractLoader(self.backend).load(_MEMBER, frozenset())
        assert loaded.violations == ()
        return [v.key for v in DiffLocalGate(0.95).check(loaded.dataset)]


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory) -> dict[str, _Run]:
    """Duas execuções completas: csv com um job e sqlite com quatro, para as conferências."""
    result: dict[str, _Run] = {}
    for adapter, jobs in (("csv", "1"), ("sqlite", "4")):
        run = _Run(tmp_path_factory.mktemp(adapter) / "run", adapter)
        assert run.command("--jobs", jobs) == 0
        result[adapter] = run
    return result


@pytest.fixture(params=["csv", "sqlite"])
def finished(request: pytest.FixtureRequest, runs: dict[str, _Run]) -> _Run:
    return runs[request.param]


def test_every_pull_request_with_production_files_is_measured(finished: _Run) -> None:
    rows = finished.rows()

    assert len(rows) == len(_NAMES) * _PER_REPO
    assert {row[6] for row in rows} == {"ok"}


def test_the_gate_passes_on_the_stored_rows(finished: _Run) -> None:
    assert finished.violations() == []


def test_the_summary_has_the_language_and_the_repositories(finished: _Run) -> None:
    lines = finished.summary().splitlines()

    assert [line.split(",")[:2] for line in lines[1:]] == [
        ["linguagem", "python"],
        ["repositorio", "acme__app"],
        ["repositorio", "acme__lib"],
    ]
    assert lines[1].split(",")[2:6] == ["16", "16", "0", "1.0000"]


def test_csv_with_one_job_and_sqlite_with_four_give_the_same_data(runs: dict[str, _Run]) -> None:
    assert runs["sqlite"].rows() == runs["csv"].rows()
    assert runs["sqlite"].summary() == runs["csv"].summary()


def test_the_csv_adapter_writes_the_validation_folder(runs: dict[str, _Run]) -> None:
    folder = runs["csv"].config.run.data_dir / "validacao"

    assert sorted(path.name for path in folder.iterdir()) == [
        "diff_local_P5.csv",
        "diff_local_resumo_P5.csv",
    ]


def test_running_again_skips_the_repositories_and_force_gives_the_same_rows(
    runs: dict[str, _Run], capsys: pytest.CaptureFixture[str]
) -> None:
    run = runs["csv"]
    before = run.rows()
    capsys.readouterr()

    assert run.command() == 0
    assert "0 completed, 2 skipped, 0 failed" in capsys.readouterr().out
    assert run.command("--force") == 0

    assert run.rows() == before


def test_only_runs_one_repository(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run = _Run(tmp_path / "run", "csv")

    assert run.command("--only", "acme__lib") == 0

    assert {row[0] for row in run.rows()} == {"acme__lib"}
    assert "1 completed" in capsys.readouterr().out


def test_the_gate_fails_when_the_full_extraction_disagrees(tmp_path: Path) -> None:
    run = _Run(tmp_path / "run", "csv", transform=_blind)

    assert run.command() == 0  # a etapa mede; quem reprova é a regra de validação

    assert run.violations() == ["python"]


def test_a_missing_pr_arestas_table_means_nothing_to_measure(tmp_path: Path) -> None:
    run = _Run(tmp_path / "run", "csv")
    run.backend.writer(PR_EDGES_SCHEMA, _MEMBER.value).overwrite([])

    assert run.command() == 0
    assert run.rows() == []
