"""A janela fixa nos PRs, de ponta a ponta, nos dois adaptadores e sem rede.

Sem ``[study]`` o resultado é o do piloto, byte a byte, a menos da coluna nova e vazia
``janela_fixa``; a referência (``tests/fixtures/pilot_unchanged``) foi gerada pelo código anterior a
esta tarefa. Com ``[study]`` conferimos a janela fixa, a união dos intervalos, o controle de
qualidade, a validação e que ``jobs=1`` e ``jobs=4`` gravam o mesmo conteúdo.
"""

import csv
import io
import re
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.cli.check_repo import main as check_repo
from revarq.cli.collect_prs import main as collect_prs
from revarq.cli.collect_releases import main as collect_releases
from revarq.cli.validate import main as validate
from revarq.config.loader import load_config
from tests.e2e.census_run import PIPELINE, CensusRun
from tests.e2e.world import build_census_world

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "pilot_unchanged"
_PREPARATION = (collect_releases, check_repo, collect_prs)
_STUDY = '\n[study]\nwindow_end = "2023-09-30"\nwindow_count = 6\n'
_UNCHANGED_TABLES = ("pr_arquivos_P5.csv", "commits_pr_P5.csv")


@pytest.fixture(params=("csv", "sqlite"))
def adapter(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def _run(directory: Path, adapter: str, *, study: bool) -> CensusRun:
    run = CensusRun(directory, adapter, world=build_census_world())
    if study:
        run.config_file.write_text(run.config_file.read_text(encoding="utf-8") + _STUDY)
    return run


def _without_last_column(data: bytes) -> bytes:
    """Reescreve o CSV sem a última coluna, com as mesmas regras de aspas do exportador."""
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    for row in csv.reader(io.StringIO(data.decode("utf-8"), newline="")):
        writer.writerow(row[:-1])
    return out.getvalue().encode("utf-8")


def test_without_study_the_output_is_the_pilot_output_byte_for_byte(
    adapter: str, tmp_path: Path
) -> None:
    run = _run(tmp_path / "run", adapter, study=False)
    assert run.run(_PREPARATION) == [0, 0, 0]

    exported = run.export()

    golden = (_FIXTURES / "pr_dados_P5.csv").read_bytes()
    new = exported["pr_dados_P5.csv"]
    header, *_ = new.decode("utf-8").splitlines()
    assert header.endswith(",cria_ou_remove_modulo,janela_fixa")
    assert _without_last_column(new) == golden
    assert all(pr.fixed_window is None for pr in run.records(PULL_REQUESTS_SCHEMA))
    for name in _UNCHANGED_TABLES:
        assert exported[name] == (_FIXTURES / name).read_bytes(), name


def test_with_study_the_other_columns_are_the_pilot_ones_for_the_release_pull_requests(
    adapter: str, tmp_path: Path
) -> None:
    plain = _run(tmp_path / "plain", adapter, study=False)
    studied = _run(tmp_path / "studied", adapter, study=True)
    plain.run(_PREPARATION)
    studied.run(_PREPARATION)

    grid = load_config(studied.config_file).study.grid()
    before = {(pr.repo_id, pr.pr_id): pr for pr in plain.records(PULL_REQUESTS_SCHEMA)}
    after = {(pr.repo_id, pr.pr_id): pr for pr in studied.records(PULL_REQUESTS_SCHEMA)}
    # o mundo do censo só tem PRs dentro das releases: a grade não acrescenta nenhum
    assert after.keys() == before.keys()
    for key, old in before.items():
        new = after[key]
        assert new.window == old.window
        assert new.fixed_window == grid.window_of(new.merged_at)
        same = {k: v for k, v in asdict(new).items() if k not in {"fixed_window"}}
        assert same == {k: v for k, v in asdict(old).items() if k not in {"fixed_window"}}
    assert any(pr.fixed_window is not None for pr in after.values())
    assert any(pr.fixed_window is None for pr in after.values())


def test_with_study_the_quality_control_and_the_validation_pass(
    adapter: str, tmp_path: Path
) -> None:
    run = _run(tmp_path / "run", adapter, study=True)
    # a etapa extract-pr-edges não faz parte da sequência do piloto: até ela rodar, a validação
    # aponta, e só ela, os PRs da grade fixa sem linha em pr_arestas
    assert run.pipeline() == [0] * (len(PIPELINE) - 1) + [1]

    assert all(row.ok for row in run.qc_rows())
    report = run.validation_report()
    assert "fixed_window_matches_merge_date" not in report
    assert "[pr_edges_cover_the_census]" in report
    assert set(re.findall(r"\[(\w+)\]", report)) == {"pr_edges_cover_the_census"}


def test_jobs_one_and_four_export_the_same_bytes(adapter: str, tmp_path: Path) -> None:
    serial = _run(tmp_path / "serial", adapter, study=True)
    parallel = _run(tmp_path / "parallel", adapter, study=True)
    serial.run((collect_releases, check_repo))
    parallel.run((collect_releases, check_repo))
    serial.run([collect_prs], "--jobs", "1")
    parallel.run([collect_prs], "--jobs", "4")

    assert serial.export() == parallel.export()


def test_csv_and_sqlite_export_the_same_bytes_with_study(tmp_path: Path) -> None:
    exports = []
    for adapter in ("csv", "sqlite"):
        run = _run(tmp_path / adapter, adapter, study=True)
        run.run(_PREPARATION)
        exports.append(run.export()["pr_dados_P5.csv"])

    assert exports[0] == exports[1]


def test_a_resumed_run_with_study_fetches_nothing_again(adapter: str, tmp_path: Path) -> None:
    run = _run(tmp_path / "run", adapter, study=True)
    run.run(_PREPARATION)
    fetched = dict(run.world.source.fetched)

    assert run.run([collect_prs]) == [0]

    assert dict(run.world.source.fetched) == fetched


def test_validation_flags_a_tampered_fixed_window(adapter: str, tmp_path: Path) -> None:
    run = _run(tmp_path / "run", adapter, study=True)
    run.run(_PREPARATION)
    victim = next(pr for pr in run.records(PULL_REQUESTS_SCHEMA) if pr.fixed_window is not None)
    tampered = replace(victim, fixed_window=(victim.fixed_window or 0) + 1)
    run.backend.writer(PULL_REQUESTS_SCHEMA, run.member.value).replace_matching(
        lambda pr: (pr.repo_id, pr.pr_id) == (victim.repo_id, victim.pr_id), [tampered]
    )

    assert run.run([validate]) == [1]
    assert "[fixed_window_matches_merge_date]" in run.validation_report()
