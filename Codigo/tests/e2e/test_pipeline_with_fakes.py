"""Etapas 1 a 10 de ponta a ponta, pelos comandos, com o ``Container`` ligado aos fakes.

Cobre: a avaliação dos candidatos da etapa 1; as etapas 2 a 10 (releases, checagem, PRs, arestas,
acoplamento, delta, validação, consolidação e métricas) sobre 3 repositórios Python do mesmo
integrante (P5); a validação aprovada; consolidados e métricas não vazios; a idempotência
(rodar tudo de novo não muda nenhum arquivo); ``--force`` (refaz as unidades e dá os mesmos
arquivos); e ``--only``.

Não cobre: o sorteio da etapa 1. O ``Scenario`` só tem repositórios Python, e o sorteio exige
aprovados nas três linguagens (titulares mais reservas de cada uma). Por isso o teste só confere
que o sorteio aborta com a contagem de aprovados, e grava como titulares do P5 os candidatos
aprovados no lugar do sorteio. O sorteio e a gravação dos seis ``repos_Pn`` têm teste próprio no
``Container`` (``tests/unit/factories/test_container.py``) e em ``draw.py``. Também não cobre a
promoção de reservas (todos passam em C11 e C12), nem os comandos externos reais.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.adapters.storage.schemas.coupling import COUPLING_SCHEMA
from revarq.adapters.storage.schemas.deltas import DELTAS_SCHEMA
from revarq.adapters.storage.schemas.edges import EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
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
from revarq.config.app_config import AppConfig
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.factories.container import CONSOLIDATED_SUFFIX, FINAL_SUFFIX, Container
from tests.e2e.world import World, build_world
from tests.fakes.app_config_builders import build_app_config

type _Command = Callable[[Sequence[str] | None], int]

_MEMBER = Member.P5
_STAGES_AFTER_SELECTION: tuple[_Command, ...] = (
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
_APPENDED_LOG = "execucao_P5.log"
_RELEASES = 6
_PRS_PER_REPO = 35  # censo: 30 elegíveis, 4 de bot e 1 só de testes por repositório


@dataclass(frozen=True, slots=True)
class _Pipeline:
    config_file: Path
    config: AppConfig
    world: World

    @property
    def data_dir(self) -> Path:
        return self.config.run.data_dir

    @property
    def backend(self) -> CsvStorageBackend:
        return CsvStorageBackend(self.data_dir)

    def run(self, command: _Command, *options: str) -> int:
        return command(["--config", str(self.config_file), *options])

    def run_all(self, *options: str) -> list[int]:
        return [self.run(command, *options) for command in _STAGES_AFTER_SELECTION]

    def files(self) -> dict[str, bytes]:
        """Todo arquivo de dados, sem o log de execução, que só cresce."""
        found = (path for path in self.data_dir.rglob("*") if path.is_file())
        return {
            str(path.relative_to(self.data_dir)): path.read_bytes()
            for path in found
            if path.name != _APPENDED_LOG
        }


def _names(repos: Iterable[RepoId]) -> list[str]:
    return sorted(repo.value for repo in repos)


@pytest.fixture
def pipeline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Pipeline:
    world = build_world()
    config = build_app_config(tmp_path, _MEMBER)
    monkeypatch.setattr(
        "revarq.cli.common.Container", lambda loaded: Container(loaded, {}, world.overrides)
    )
    return _Pipeline(tmp_path / "revarq.toml", config, world)


def _draw_in_place_of_the_stage(pipeline: _Pipeline) -> None:
    """Grava como titulares os candidatos aprovados; o sorteio não roda com uma só linguagem."""
    candidates = pipeline.backend.reader(CANDIDATES_SCHEMA, _MEMBER.value).read_all()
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
    pipeline.backend.writer(REPOS_SCHEMA, _MEMBER.value).overwrite(starters)


@pytest.fixture
def ran(pipeline: _Pipeline) -> _Pipeline:
    """O pipeline depois da etapa 1 e de todas as outras, com as saídas de cada comando."""
    assert pipeline.run(select_repos) == 1
    _draw_in_place_of_the_stage(pipeline)
    assert pipeline.run_all() == [0] * len(_STAGES_AFTER_SELECTION)
    return pipeline


def test_selection_evaluates_every_candidate_and_stops_at_the_draw(
    pipeline: _Pipeline, capsys: pytest.CaptureFixture[str]
) -> None:
    code = pipeline.run(select_repos)

    candidates = pipeline.backend.reader(CANDIDATES_SCHEMA, _MEMBER.value).read_all()
    assert code == 1
    assert "typescript: 0 approved candidates" in capsys.readouterr().err
    assert _names(item.repo_id for item in candidates) == _names(pipeline.world.repos)
    assert all(item.accepted for item in candidates)
    assert not (pipeline.data_dir / "dados" / "repos_P5.csv").exists()


def test_every_stage_writes_the_member_files(ran: _Pipeline) -> None:
    backend = ran.backend
    repos = ran.world.repos

    starters = backend.reader(REPOS_SCHEMA, _MEMBER.value).read_all()
    releases = backend.reader(RELEASES_SCHEMA, _MEMBER.value).read_all()
    pull_requests = backend.reader(PULL_REQUESTS_SCHEMA, _MEMBER.value).read_all()

    assert [item.module_count for item in starters] == [5] * len(repos)
    assert len(releases) == _RELEASES * len(repos)
    assert len(pull_requests) == _PRS_PER_REPO * len(repos)
    assert backend.reader(EDGES_SCHEMA, _MEMBER.value).read_all()
    assert backend.reader(COUPLING_SCHEMA, _MEMBER.value).read_all()
    assert backend.reader(DELTAS_SCHEMA, _MEMBER.value).read_all()


def test_the_validation_passes(ran: _Pipeline) -> None:
    report = (ran.data_dir / "logs" / "validacao_P5.txt").read_text(encoding="utf-8")

    assert report == "OK\n"


def test_consolidated_files_and_metrics_are_not_empty(ran: _Pipeline) -> None:
    backend = ran.backend

    assert backend.reader(RELEASES_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert backend.reader(PULL_REQUESTS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert backend.reader(EDGES_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert backend.reader(COUPLING_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert backend.reader(DELTAS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    final = backend.reader(REPOS_SCHEMA, FINAL_SUFFIX).read_all()
    assert _names(item.repo_id for item in final) == _names(ran.world.repos)
    assert backend.reader(PULL_REQUEST_METRICS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()
    assert backend.reader(RELEASE_METRICS_SCHEMA, CONSOLIDATED_SUFFIX).read_all()


def test_running_everything_again_skips_the_done_units_and_changes_no_file(
    ran: _Pipeline, capsys: pytest.CaptureFixture[str]
) -> None:
    before = ran.files()
    assert "metricas/metricas_pr_consolidado.csv" in before
    capsys.readouterr()

    assert ran.run_all() == [0] * len(_STAGES_AFTER_SELECTION)

    assert ran.files() == before
    assert "collect-pull-requests: 0 completed, 3 skipped, 0 failed" in capsys.readouterr().out


def test_force_recomputes_the_units_and_gets_the_same_files(
    ran: _Pipeline, capsys: pytest.CaptureFixture[str]
) -> None:
    before = ran.files()
    capsys.readouterr()

    assert ran.run_all("--force") == [0] * len(_STAGES_AFTER_SELECTION)

    assert ran.files() == before
    assert "collect-pull-requests: 3 completed, 0 skipped, 0 failed" in capsys.readouterr().out


def test_only_limits_a_stage_to_one_repository(
    pipeline: _Pipeline, capsys: pytest.CaptureFixture[str]
) -> None:
    pipeline.run(select_repos)
    _draw_in_place_of_the_stage(pipeline)
    repo = pipeline.world.repos[1]
    capsys.readouterr()

    code = pipeline.run(collect_releases, "--only", repo.value)

    releases = pipeline.backend.reader(RELEASES_SCHEMA, _MEMBER.value).read_all()
    assert code == 0
    assert {item.repo_id for item in releases} == {repo}
    assert "1 completed" in capsys.readouterr().out
