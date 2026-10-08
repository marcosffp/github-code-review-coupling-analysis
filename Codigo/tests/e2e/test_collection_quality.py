"""Controle de qualidade da coleta e metadados de execução, de ponta a ponta (tarefa 308).

Roda as etapas 2 a 8 pelos comandos, com fakes nas bordas, nos dois adaptadores de storage, e
confere o ``logs/qc_coleta_P5.csv``, o ``logs/metadados_P5.json`` e a falha da validação.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from revarq.adapters.qc.csv_collection_qc_store import CsvCollectionQcStore
from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.cli.aggregate_coupling import main as aggregate_coupling
from revarq.cli.check_repo import main as check_repo
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.collect_releases import main as collect_releases
from revarq.cli.compute_delta import main as compute_delta
from revarq.cli.extract_edges import main as extract_edges
from revarq.cli.select_repos import main as select_repos
from revarq.cli.validate import main as validate
from revarq.domain.models.member import Member
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.factories.container import Container
from revarq.factories.storage_factory import StorageFactory
from tests.e2e.world import FIXED_CODE_HASH, build_world
from tests.fakes.app_config_builders import build_app_config

type _Command = Callable[[Sequence[str] | None], int]

_MEMBER = Member.P5
_TOKEN = "ghp_THIS_SECRET_MUST_NEVER_BE_WRITTEN_1234567890"
_STAGES: tuple[_Command, ...] = (
    collect_releases,
    check_repo,
    collect_prs,
    extract_edges,
    aggregate_coupling,
    compute_delta,
    validate,
)


class _Run:
    def __init__(self, directory: Path, adapter: str, monkeypatch: pytest.MonkeyPatch) -> None:
        directory.mkdir()
        self.config = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        world = build_world()
        self.repos = world.repos
        config = self.config
        environ = {config.github.tokens_env: _TOKEN}
        monkeypatch.setattr(
            "revarq.cli.common.Container",
            lambda loaded: Container(loaded, environ, world.overrides),
        )
        self.data_dir = config.run.data_dir
        self.backend = StorageFactory().create(config.storage.adapter, self.data_dir)

    def command(self, command: _Command, *options: str) -> int:
        return command(["--config", str(self.config_file), *options])

    def run_all(self) -> list[int]:
        return [self.command(command) for command in _STAGES]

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

    @property
    def qc_path(self) -> Path:
        return self.data_dir / "logs" / "qc_coleta_P5.csv"

    @property
    def metadata_path(self) -> Path:
        return self.data_dir / "logs" / "metadados_P5.json"

    def qc(self) -> CsvCollectionQcStore:
        return CsvCollectionQcStore(self.qc_path)


@pytest.fixture(params=["csv", "sqlite"])
def finished(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> _Run:
    run = _Run(tmp_path / request.param, request.param, monkeypatch)
    assert run.command(select_repos) == 1  # o sorteio aborta com uma só linguagem
    run.draw_in_place_of_the_stage()
    assert run.run_all() == [0] * len(_STAGES)
    return run


def test_every_repository_has_a_passing_qc_row(finished: _Run) -> None:
    rows = finished.qc().read_all()

    assert {row.repo_id for row in rows} == set(finished.repos)
    for row in rows:
        assert row.ok
        assert row.search_sum is not None
        assert row.stored_prs == row.search_sum > 0
        assert (row.edge_overlaps, row.searches_at_cap, row.truncated_prs) == (0, 0, 0)
    lines = finished.qc_path.read_text(encoding="utf-8").splitlines()
    assert lines[0].split(",")[:3] == ["repo_id", "prs_no_armazenamento", "soma_das_buscas"]
    assert all(line.endswith(",1") for line in lines[1:])


def test_a_forced_recollection_gives_the_same_qc_file(finished: _Run) -> None:
    before = finished.qc_path.read_bytes()

    assert finished.command(collect_prs, "--force") == 0

    assert finished.qc_path.read_bytes() == before


def test_recollecting_one_repository_keeps_the_other_rows_and_the_same_bytes(
    finished: _Run,
) -> None:
    before = finished.qc_path.read_bytes()

    assert finished.command(collect_prs, "--only", finished.repos[0].value, "--force") == 0

    assert finished.qc_path.read_bytes() == before


def test_validation_fails_and_names_the_repository_when_the_qc_is_not_ok(
    finished: _Run, capsys: pytest.CaptureFixture[str]
) -> None:
    victim = finished.qc().read_all()[0]
    finished.qc().save(replace(victim, search_sum=(victim.search_sum or 0) + 5))
    capsys.readouterr()

    assert finished.command(validate) == 1

    out = capsys.readouterr().out
    assert f"collection_qc_failed] qc_coleta.csv {victim.repo_id.value}" in out
    report = (finished.data_dir / "logs" / "validacao_P5.txt").read_text(encoding="utf-8")
    assert victim.repo_id.value in report
    assert "searches found" in report


def test_validation_fails_with_a_search_at_the_cap_or_truncated_pull_requests(
    finished: _Run,
) -> None:
    first, second = finished.qc().read_all()[:2]
    finished.qc().save(replace(first, searches_at_cap=1))
    finished.qc().save(replace(second, truncated_prs=3))

    assert finished.command(validate) == 1

    report = (finished.data_dir / "logs" / "validacao_P5.txt").read_text(encoding="utf-8")
    assert f"qc_coleta.csv {first.repo_id.value}: " in report
    assert "result cap" in report
    # o número de truncados é relido do armazenamento (nenhum PR está marcado): a linha se corrige
    assert f"qc_coleta.csv {second.repo_id.value}" not in report


def test_validation_fails_when_a_repository_has_pull_requests_and_no_qc_row(
    finished: _Run,
) -> None:
    finished.qc_path.unlink()

    assert finished.command(validate) == 1

    report = (finished.data_dir / "logs" / "validacao_P5.txt").read_text(encoding="utf-8")
    assert report.count("no collection QC row was recorded") == len(finished.repos)


def test_the_metadata_file_has_the_run_facts_and_every_stage(finished: _Run) -> None:
    metadata = json.loads(finished.metadata_path.read_text(encoding="utf-8"))

    assert metadata["codigo_hash"] == FIXED_CODE_HASH
    assert metadata["semente"] == finished.config.run.seed
    assert metadata["variavel_do_token"] == "GITHUB_TOKENS"
    assert metadata["ferramentas"]["python"] == "3.12.0"
    assert metadata["data_da_coleta"].endswith("Z")
    assert set(metadata["etapas"]) == {
        "collect-releases",
        "check-repository",
        "collect-pull-requests",
        "extract-edges",
        "aggregate-coupling",
        "compute-delta",
        "validate",
    }
    stage = metadata["etapas"]["collect-pull-requests"]
    assert stage["unidades_com_falha"] == []
    assert stage["requisicoes"] is None  # as fontes são falsas: nenhum cliente HTTP foi aberto


def test_no_file_written_by_the_pipeline_contains_the_token_value(finished: _Run) -> None:
    files = [path for path in finished.data_dir.rglob("*") if path.is_file()]

    assert finished.metadata_path in files
    leaks = [path for path in files if _TOKEN.encode() in path.read_bytes()]
    assert leaks == []
