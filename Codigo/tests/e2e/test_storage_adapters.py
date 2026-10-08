"""O pipeline até a validação, a consolidação e as métricas, com cada adaptador de storage.

Roda as mesmas etapas do teste com fakes (``test_pipeline_with_fakes``) com ``adapter = "csv"`` e
com ``adapter = "sqlite"`` e confere que os registros lógicos de todos os schemas são iguais, que
a validação passa nos dois e que rodar tudo de novo não muda nada.

Não cobre: o sorteio da etapa 1 (veja ``test_pipeline_with_fakes``), a análise (``revarq-analyze``)
e a exportação para CSV (tarefa 309).
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.adapters.storage.schemas.coupling import COUPLING_SCHEMA
from revarq.adapters.storage.schemas.deltas import DELTAS_SCHEMA
from revarq.adapters.storage.schemas.edges import EDGES_SCHEMA
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.cli.aggregate_coupling import main as aggregate_coupling
from revarq.cli.check_repo import main as check_repo
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.collect_releases import main as collect_releases
from revarq.cli.compute_delta import main as compute_delta
from revarq.cli.compute_metrics import main as compute_metrics
from revarq.cli.consolidate import main as consolidate
from revarq.cli.extract_edges import main as extract_edges
from revarq.cli.select_repos import main as select_repos
from revarq.cli.validate import main as validate
from revarq.domain.models.member import Member
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.factories.container import CONSOLIDATED_SUFFIX, FINAL_SUFFIX, Container
from revarq.factories.storage_factory import StorageFactory
from tests.e2e.world import build_world
from tests.fakes.app_config_builders import build_app_config

type _Command = Callable[[Sequence[str] | None], int]

_MEMBER = Member.P5
_STAGES: tuple[_Command, ...] = (
    collect_releases,
    check_repo,
    collect_prs,
    extract_edges,
    aggregate_coupling,
    compute_delta,
    validate,
    consolidate,
    compute_metrics,
)
_MEMBER_SCHEMAS: tuple[Schema[Any], ...] = (
    CANDIDATES_SCHEMA,
    REPOS_SCHEMA,
    RELEASES_SCHEMA,
    PULL_REQUESTS_SCHEMA,
    PULL_REQUEST_FILES_SCHEMA,
    REVIEWS_SCHEMA,
    INLINE_COMMENTS_SCHEMA,
    CONVERSATION_COMMENTS_SCHEMA,
    PULL_REQUEST_COMMITS_SCHEMA,
    EDGES_SCHEMA,
    COUPLING_SCHEMA,
    DELTAS_SCHEMA,
)
_CONSOLIDATED_SCHEMAS: tuple[Schema[Any], ...] = (
    RELEASES_SCHEMA,
    PULL_REQUESTS_SCHEMA,
    PULL_REQUEST_FILES_SCHEMA,
    REVIEWS_SCHEMA,
    INLINE_COMMENTS_SCHEMA,
    CONVERSATION_COMMENTS_SCHEMA,
    PULL_REQUEST_COMMITS_SCHEMA,
    EDGES_SCHEMA,
    COUPLING_SCHEMA,
    DELTAS_SCHEMA,
    REPOS_SCHEMA,
    PULL_REQUEST_METRICS_SCHEMA,
    RELEASE_METRICS_SCHEMA,
)


class _Run:
    def __init__(self, directory: Path, adapter: str, monkeypatch: pytest.MonkeyPatch) -> None:
        self.config = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        self.world = build_world()
        world = self.world
        config = self.config
        monkeypatch.setattr(
            "revarq.cli.common.Container", lambda loaded: Container(loaded, {}, world.overrides)
        )
        self.backend: StorageBackend = StorageFactory().create(
            config.storage.adapter, config.run.data_dir
        )

    def command(self, command: _Command, *options: str) -> int:
        return command(["--config", str(self.config_file), *options])

    def run_all(self, *options: str) -> list[int]:
        return [self.command(command, *options) for command in _STAGES]

    def draw_in_place_of_the_stage(self) -> None:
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

    def rows(self) -> dict[str, list[tuple[str, ...]]]:
        """Os registros lógicos de cada schema, como células de texto do contrato."""
        found: dict[str, list[tuple[str, ...]]] = {}
        for schema in _MEMBER_SCHEMAS:
            found[f"{schema.name}_{_MEMBER.value}"] = self._cells(schema, _MEMBER.value)
        for schema in _CONSOLIDATED_SCHEMAS:
            suffix = FINAL_SUFFIX if schema is REPOS_SCHEMA else CONSOLIDATED_SUFFIX
            found[f"{schema.name}_{suffix}"] = self._cells(schema, suffix)
        found["progresso"] = sorted(
            (record.stage, record.unit, record.status.value, record.reason or "")
            for record in self.backend.reader(PROGRESS_SCHEMA, _MEMBER.value).read_all()
        )
        return found

    def _cells(self, schema: Schema[Any], suffix: str) -> list[tuple[str, ...]]:
        records = self.backend.reader(schema, suffix).read_all()
        return [tuple(schema.encode(record).values()) for record in records]

    def validation_report(self) -> str:
        path = self.config.run.data_dir / "logs" / "validacao_P5.txt"
        return path.read_text(encoding="utf-8")


def _new_run(directory: Path, adapter: str, monkeypatch: pytest.MonkeyPatch) -> _Run:
    directory.mkdir()
    return _Run(directory, adapter, monkeypatch)


@pytest.fixture(params=["csv", "sqlite"])
def finished(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> _Run:
    run = _new_run(tmp_path / request.param, request.param, monkeypatch)
    assert run.command(select_repos) == 1  # o sorteio aborta com uma só linguagem
    run.draw_in_place_of_the_stage()
    assert run.run_all() == [0] * len(_STAGES)
    return run


def test_every_stage_runs_to_the_end_and_the_validation_passes(finished: _Run) -> None:
    rows = finished.rows()

    assert finished.validation_report() == "OK\n"
    assert all(rows[name] for name in rows if name.endswith(("_P5", "_consolidado", "_final")))
    assert rows["progresso"]


def test_the_comment_text_of_every_pull_request_arrives_untouched(finished: _Run) -> None:
    backend = finished.backend
    reviews = backend.reader(REVIEWS_SCHEMA, _MEMBER.value).read_all()
    inline = backend.reader(INLINE_COMMENTS_SCHEMA, _MEMBER.value).read_all()
    conversation = backend.reader(CONVERSATION_COMMENTS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()

    assert {r.body for r in reviews} == {
        'looks good, but "mind the edge case"\nthanks \U0001f600',
        "automated checks passed",
    }
    assert {r.body for r in inline} == {'why not use a set here?\r\nsee: "a, b"'}
    assert 'why not use a set here?\r\nsee: "a, b"' in {r.body for r in conversation}


def test_running_everything_again_changes_no_record(finished: _Run) -> None:
    before = finished.rows()

    assert finished.run_all() == [0] * len(_STAGES)

    assert finished.rows() == before


def test_both_adapters_produce_the_same_logical_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results: dict[str, dict[str, list[tuple[str, ...]]]] = {}
    for adapter in ("csv", "sqlite"):
        run = _new_run(tmp_path / adapter, adapter, monkeypatch)
        run.command(select_repos)
        run.draw_in_place_of_the_stage()
        assert run.run_all() == [0] * len(_STAGES)
        results[adapter] = run.rows()

    assert results["sqlite"] == results["csv"]


def test_the_sqlite_adapter_writes_database_files_and_no_csv_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _new_run(tmp_path / "sqlite", "sqlite", monkeypatch)
    run.command(select_repos)
    run.draw_in_place_of_the_stage()
    assert run.run_all() == [0] * len(_STAGES)

    data_dir = run.config.run.data_dir
    names = {path.name for path in data_dir.rglob("*.sqlite")}
    assert {"revarq_P5.sqlite", "revarq_consolidado.sqlite", "revarq_final.sqlite"} <= names
    # a única exceção é o controle de qualidade, que o protocolo (7.12) define como um CSV de log
    csv_files = sorted(path.relative_to(data_dir).as_posix() for path in data_dir.rglob("*.csv"))
    assert csv_files == ["logs/qc_coleta_P5.csv"]


def test_sqlite_with_four_jobs_gives_the_same_rows_as_one_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results: list[dict[str, list[tuple[str, ...]]]] = []
    for jobs in ("1", "4"):
        run = _new_run(tmp_path / f"jobs{jobs}", "sqlite", monkeypatch)
        run.command(select_repos)
        run.draw_in_place_of_the_stage()
        assert run.run_all("--jobs", jobs) == [0] * len(_STAGES)
        results.append(run.rows())

    assert results[1] == results[0]
