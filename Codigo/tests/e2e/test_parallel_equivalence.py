"""Regra de ouro do plano 8: com a mesma entrada, ``jobs=4`` grava os mesmos bytes que ``jobs=1``.

Roda a etapa 1 e as etapas 2 a 11, pelos comandos, com os casos de uso reais e só fakes nas
bordas (GitHub, git, extratores). Cada execução usa o seu ``tmp_path``, o mesmo relógio fixo e a
mesma semente. O roster tem quatro titulares e duas reservas; um titular e a primeira reserva
reprovam em C11, de modo que a promoção encadeada em três passadas também roda em paralelo.

Compara byte a byte todo arquivo gravado, de ``dados/``, ``metricas/``, ``analise/``,
``graficos/`` e ``logs/`` (o checkpoint e o relatório de validação), com uma única exceção: o log
de execução (``logs/execucao_*.log``), que traz tempos e a ordem em que as threads terminaram.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.candidates import CANDIDATES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.cli.aggregate_coupling import main as aggregate_coupling
from revarq.cli.analyze import main as analyze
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
from revarq.factories.container import Container
from tests.e2e.world import build_world
from tests.fakes.app_config_builders import build_app_config

type _Command = Callable[[Sequence[str] | None], int]

_MEMBER = Member.P5
_JOBS = 4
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
    analyze,
)
_NOT_COMPARED = "execucao_"
_WORLD_SIZE = 6
_THIN = frozenset({"gadgets", "thingies"})
_STARTERS = ("doodads", "gadgets", "gizmos", "widgets")
_RESERVES = ("thingies", "whatsits")
_FIRST_RESERVE_POSITION = 21


@dataclass(frozen=True, slots=True)
class _Run:
    """Uma execução completa do pipeline numa pasta própria."""

    root: Path
    config_file: Path

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    def command(self, command: _Command, *options: str) -> int:
        return command(["--config", str(self.config_file), *options])

    def stages(self, *options: str) -> list[int]:
        return [self.command(stage, *options) for stage in _STAGES]

    def files(self) -> dict[str, bytes]:
        """Todo arquivo gravado, menos o log de execução (tempos e ordem de término)."""
        found = (path for path in self.data_dir.rglob("*") if path.is_file())
        return {
            str(path.relative_to(self.data_dir)): path.read_bytes()
            for path in found
            if not path.name.startswith(_NOT_COMPARED)
        }


def _prepare(root: Path, monkeypatch: pytest.MonkeyPatch, *, toml_jobs: int | None = None) -> _Run:
    """Config, mundo falso e Container ligados; ``toml_jobs`` escreve ``jobs`` no arquivo."""
    root.mkdir(parents=True, exist_ok=True)
    build_app_config(root, _MEMBER)
    config_file = root / "revarq.toml"
    if toml_jobs is not None:
        text = config_file.read_text(encoding="utf-8")
        assert "jobs = 1 " in text
        config_file.write_text(text.replace("jobs = 1 ", f"jobs = {toml_jobs} "), "utf-8")
    world = build_world(_WORLD_SIZE, _THIN)
    monkeypatch.setattr(
        "revarq.cli.common.Container",
        lambda loaded: Container(loaded, {}, world.overrides),
    )
    return _Run(root, config_file)


def _draw_in_place_of_the_stage(run: _Run) -> None:
    """Titulares e reservas à mão: o sorteio exige as três linguagens e o mundo só tem Python."""
    backend = CsvStorageBackend(run.data_dir)
    candidates = {
        candidate.repo_id.name: candidate
        for candidate in backend.reader(CANDIDATES_SCHEMA, _MEMBER.value).read_all()
    }
    rows = [
        RepositoryRecord(
            repo_id=candidates[name].repo_id,
            member=_MEMBER,
            language=candidates[name].language,
            status=status,
            stable_release_count=candidates[name].stable_release_count,
            merged_pr_total=candidates[name].merged_pr_total,
            reviewed_pr_ratio=candidates[name].reviewed_pr_ratio,
            bot_pr_ratio=candidates[name].bot_pr_ratio,
            draw_position=position,
        )
        for names, status, first in (
            (_STARTERS, RepositoryStatus.STARTER, 1),
            (_RESERVES, RepositoryStatus.RESERVE, _FIRST_RESERVE_POSITION),
        )
        for position, name in enumerate(names, start=first)
    ]
    backend.writer(REPOS_SCHEMA, _MEMBER.value).overwrite(rows)


def _full_run(
    root: Path, monkeypatch: pytest.MonkeyPatch, *options: str, toml_jobs: int | None = None
) -> _Run:
    run = _prepare(root, monkeypatch, toml_jobs=toml_jobs)
    assert run.command(select_repos, *options) == 1  # o sorteio aborta: falta TypeScript
    _draw_in_place_of_the_stage(run)
    assert run.stages(*options) == [0] * len(_STAGES)
    return run


@pytest.fixture
def serial(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Run:
    return _full_run(tmp_path / "serial", monkeypatch, "--jobs", "1")


def test_the_serial_run_covers_every_stage_and_the_promotion_chain(serial: _Run) -> None:
    files = serial.files()
    roster = CsvStorageBackend(serial.data_dir).reader(REPOS_SCHEMA, _MEMBER.value).read_all()
    statuses = {record.repo_id.name: record.status for record in roster}

    assert statuses == {
        "doodads": RepositoryStatus.STARTER,
        "gadgets": RepositoryStatus.REJECTED,
        "gizmos": RepositoryStatus.STARTER,
        "widgets": RepositoryStatus.STARTER,
        "thingies": RepositoryStatus.REJECTED,
        "whatsits": RepositoryStatus.STARTER,
    }
    for expected in (
        "dados/selecao_candidatos_P5.csv",
        "dados/repos_P5.csv",
        "dados/releases_P5.csv",
        "dados/pr_dados_P5.csv",
        "dados/pr_arquivos_P5.csv",
        "dados/reviews_P5.csv",
        "dados/comentarios_inline_P5.csv",
        "dados/comentarios_conversa_P5.csv",
        "dados/commits_pr_P5.csv",
        "dados/arestas_P5.csv",
        "dados/acoplamento_P5.csv",
        "dados/delta_pr_P5.csv",
        "logs/progresso_P5.csv",
        "logs/validacao_P5.txt",
        "metricas/metricas_pr_consolidado.csv",
    ):
        assert files[expected], expected
    assert any(name.startswith("analise/") for name in files)


def test_four_jobs_write_the_same_bytes_as_one(
    serial: _Run, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parallel = _full_run(tmp_path / "parallel", monkeypatch, "--jobs", str(_JOBS))

    assert parallel.files() == serial.files()


def test_jobs_from_the_toml_write_the_same_bytes_as_one(
    serial: _Run, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parallel = _full_run(tmp_path / "toml", monkeypatch, toml_jobs=_JOBS)

    assert parallel.files() == serial.files()


def test_resuming_with_four_jobs_changes_no_file_and_skips_the_done_units(
    serial: _Run,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    parallel = _full_run(tmp_path / "parallel", monkeypatch, "--jobs", str(_JOBS))
    before = parallel.files()
    capsys.readouterr()

    assert parallel.stages("--jobs", str(_JOBS)) == [0] * len(_STAGES)

    assert parallel.files() == before == serial.files()
    assert "collect-pull-requests: 0 completed, 4 skipped, 0 failed" in capsys.readouterr().out


def test_force_with_four_jobs_recomputes_and_gets_the_same_bytes(
    serial: _Run, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parallel = _full_run(tmp_path / "parallel", monkeypatch, "--jobs", str(_JOBS))
    assert parallel.command(select_repos, "--force", "--jobs", str(_JOBS)) == 1

    assert parallel.stages("--force", "--jobs", str(_JOBS)) == [0] * len(_STAGES)

    assert parallel.files() == serial.files()


def test_a_run_started_serial_and_resumed_in_parallel_matches(
    serial: _Run,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mixed = _prepare(tmp_path / "mixed", monkeypatch)
    assert mixed.command(select_repos, "--jobs", "1") == 1
    _draw_in_place_of_the_stage(mixed)
    first_half = [collect_releases, check_repo, collect_prs]
    assert [mixed.command(stage, "--jobs", "1") for stage in first_half] == [0, 0, 0]

    rest = _STAGES[len(first_half) :]
    assert [mixed.command(stage, "--jobs", str(_JOBS)) for stage in rest] == [0] * len(rest)

    assert mixed.files() == serial.files()
