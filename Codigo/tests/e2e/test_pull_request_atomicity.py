"""A coleta de PRs grava cada PR por inteiro, e a retomada não busca de novo o que já está salvo.

Injeta uma falha no meio da gravação de um PR (ao gravar a tabela de commits do PR 20) e confere,
nos dois adaptadores:

- SQLite: nenhum PR aparece sem os filhos, e nenhum filho aparece sem o PR (uma transação);
- CSV: nenhum PR aparece sem os filhos (os filhos vão primeiro); pode sobrar filho sem o PR, e
  esse PR é refeito;
- a segunda execução termina, não busca de novo os PRs gravados e dá os mesmos registros de uma
  execução sem falha.
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.csv.csv_record_writer import CsvRecordWriter
from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_table import SqliteTable
from revarq.cli.check_repo import main as check_repo
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.collect_releases import main as collect_releases
from revarq.cli.select_repos import main as select_repos
from revarq.domain.errors import PermanentError
from revarq.domain.models.member import Member
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.validation.child_rows_have_pull_request import ChildRowsHavePullRequest
from revarq.domain.validation.comment_count_matches_rows import CommentCountMatchesRows
from revarq.domain.validation.file_count_matches_rows import FileCountMatchesRows
from revarq.domain.validation.truncation_is_marked import TruncationIsMarked
from revarq.domain.validation.validation_rule import ValidationRule
from revarq.factories.container import Container
from revarq.factories.storage_factory import StorageFactory
from tests.e2e.world import World, build_world
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.fake_github import FakePullRequestSource

type _Command = Callable[[Sequence[str] | None], int]

_MEMBER = Member.P5
_FAILING_PR = 20
_PREPARATION: tuple[_Command, ...] = (collect_releases, check_repo)
_COMMITS_TABLE = "commits_pr"
_CONSISTENCY_RULES: tuple[ValidationRule, ...] = (
    CommentCountMatchesRows(),
    FileCountMatchesRows(),
    TruncationIsMarked(),
)


class _Run:
    def __init__(self, directory: Path, adapter: str, monkeypatch: pytest.MonkeyPatch) -> None:
        directory.mkdir(parents=True)
        self.config = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        self.world: World = build_world()
        world = self.world
        monkeypatch.setattr(
            "revarq.cli.common.Container", lambda loaded: Container(loaded, {}, world.overrides)
        )
        self.backend: StorageBackend = StorageFactory().create(adapter, self.config.run.data_dir)

    @property
    def source(self) -> FakePullRequestSource:
        source = self.world.overrides.pull_requests
        assert isinstance(source, FakePullRequestSource)
        return source

    def command(self, command: _Command, *options: str) -> int:
        return command(["--config", str(self.config_file), *options])

    def prepare(self) -> None:
        assert self.command(select_repos) == 1  # o sorteio aborta com uma só linguagem
        self._draw_in_place_of_the_stage()
        assert [self.command(stage) for stage in _PREPARATION] == [0, 0]

    def pull_request_rows(self) -> list[tuple[str, ...]]:
        records = self.backend.reader(PULL_REQUESTS_SCHEMA, _MEMBER.value).read_all()
        return [tuple(PULL_REQUESTS_SCHEMA.encode(record).values()) for record in records]

    def violations(self, *rules: ValidationRule) -> list[str]:
        loaded = CsvContractLoader(self.backend).load(_MEMBER, frozenset())
        found = [v for rule in rules for v in rule.check(loaded.dataset)]
        return [f"{v.rule} {v.file} {v.key}" for v in found]

    def _draw_in_place_of_the_stage(self) -> None:
        candidates = self.backend.reader(CANDIDATES_SCHEMA, _MEMBER.value).read_all()
        starters = [
            RepositoryRecord(
                repo_id=candidate.repo_id,
                member=_MEMBER,
                language=candidate.language,
                status=RepositoryStatus.STARTER,
                stable_release_count=candidate.stable_release_count,
                merged_pr_total=candidate.merged_pr_total,
                reviewed_pr_ratio=candidate.reviewed_pr_ratio,
                bot_pr_ratio=candidate.bot_pr_ratio,
                draw_position=position,
            )
            for position, candidate in enumerate(candidates, start=1)
            if candidate.accepted
        ]
        self.backend.writer(REPOS_SCHEMA, _MEMBER.value).overwrite(starters)


def _fail_when_saving_the_commits_of_the_pull_request(
    monkeypatch: pytest.MonkeyPatch, adapter: str
) -> None:
    """Faz a gravação da tabela de commits do PR ``_FAILING_PR`` falhar, depois das anteriores."""
    if adapter == "csv":
        original_csv = CsvRecordWriter.replace_matching

        def csv_replace(self: Any, predicate: Any, records: Any) -> None:
            records = list(records)
            if self._schema.name == _COMMITS_TABLE and any(
                record.pr_id == _FAILING_PR for record in records
            ):
                raise PermanentError("injected failure in the middle of a pull request")
            original_csv(self, predicate, records)

        monkeypatch.setattr(CsvRecordWriter, "replace_matching", csv_replace)
        return
    original_sql = SqliteTable.replace_scope

    def sql_replace(self: Any, connection: Any, scope: Any, rows: Any) -> None:
        if self._schema.name == _COMMITS_TABLE and scope.get("pr_id") == str(_FAILING_PR):
            raise PermanentError("injected failure in the middle of a pull request")
        original_sql(self, connection, scope, rows)

    monkeypatch.setattr(SqliteTable, "replace_scope", sql_replace)


@pytest.fixture(params=["csv", "sqlite"])
def adapter(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def clean_rows(
    adapter: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> list[tuple[str, ...]]:
    run = _Run(tmp_path / "clean", adapter, monkeypatch)
    run.prepare()
    assert run.command(collect_prs) == 0
    return run.pull_request_rows()


def test_a_failure_in_the_middle_of_a_pull_request_never_leaves_it_visible_without_children(
    adapter: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _Run(tmp_path / "failing", adapter, monkeypatch)
    run.prepare()
    with monkeypatch.context() as patch:
        _fail_when_saving_the_commits_of_the_pull_request(patch, adapter)

        assert run.command(collect_prs) == 1  # a unidade de cada repositório falha no PR 20

    stored = {row[1] for row in run.pull_request_rows()}
    assert "19" in stored
    assert str(_FAILING_PR) not in stored
    assert run.violations(*_CONSISTENCY_RULES) == []
    orphans = run.violations(ChildRowsHavePullRequest())
    if adapter == "sqlite":
        assert orphans == []  # uma transação: nem filho sem PR
    else:
        assert orphans  # o CSV grava os filhos primeiro; o PR 20 sobra sem a linha do PR


def test_the_resumed_run_fetches_only_what_is_missing_and_equals_an_uninterrupted_run(
    adapter: str,
    clean_rows: list[tuple[str, ...]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = _Run(tmp_path / "resumed", adapter, monkeypatch)
    run.prepare()
    with monkeypatch.context() as patch:
        _fail_when_saving_the_commits_of_the_pull_request(patch, adapter)
        assert run.command(collect_prs) == 1
    already_stored = {int(row[1]) for row in run.pull_request_rows()}
    calls_before = len(run.source.requested)

    assert run.command(collect_prs) == 0

    refetched = {number for numbers in run.source.requested[calls_before:] for number in numbers}
    assert not refetched & already_stored
    assert _FAILING_PR in refetched
    assert run.pull_request_rows() == clean_rows
    assert run.violations(*_CONSISTENCY_RULES, ChildRowsHavePullRequest()) == []
