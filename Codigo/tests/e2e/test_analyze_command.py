"""Etapa 11 de ponta a ponta: ``revarq-analyze`` com o ``Container`` real, sem rede.

Grava à mão pequenos consolidados com os escritores e schemas reais, roda o comando e confere
as tabelas ``analise/rq1_*`` a ``rq4_*``, os PNG de ``graficos/`` e a idempotência.
"""

from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.cli.analyze import main as analyze
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.factories.container import CONSOLIDATED_SUFFIX
from tests.fakes.analysis_builders import pr_metrics, release_metrics_record
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import pull_request_record, repository
from tests.fakes.rq3_scenarios import Rq3Scenario, rq3_input
from tests.fakes.sar_builders import module_window_sar_row

_REPOS = (("o/a", Language.PYTHON), ("o/b", Language.PYTHON), ("o/c", Language.TYPESCRIPT))
_PR_TYPES = (PullRequestType.FEAT, PullRequestType.FIX, PullRequestType.REFACTOR)
_RELEASES = 5
_PRS = 8


def _write(backend: CsvStorageBackend, schema: Schema[Any], records: list[Any]) -> None:
    backend.writer(schema, CONSOLIDATED_SUFFIX).overwrite(records)


def _pr_metrics(index: int, name: str, offset: int) -> Any:
    step = (index + offset) % 7
    return pr_metrics(
        index,
        name,
        sar=0.1 + step * 0.1,
        review_density=0.2 + step * 0.05,
        iteration_rate=0.3 + (index % 3) * 0.1,
        delta_i=0.05 * step,
        delta_relative=0.1 * step,
        changed_lines=10 + index * 7,
        pr_type=_PR_TYPES[index % len(_PR_TYPES)],
    )


def _release_metrics(position: int, name: str, offset: int) -> Any:
    return release_metrics_record(
        position,
        name,
        asi=0.2 + 0.05 * ((position * 3 + offset) % 5),
        delta_i_release=None if position == 0 else 0.03 * ((position + offset) % 4),
        mean_sar_period=None if position == 0 else 0.2 + 0.1 * ((position + offset) % 3),
    )


def _write_inputs(data_dir: Path) -> None:
    backend = CsvStorageBackend(data_dir)
    _write(
        backend,
        REPOS_SCHEMA,
        [repository(name, language=language) for name, language in _REPOS],
    )
    metrics = [
        _pr_metrics(index, name, offset)
        for offset, (name, _language) in enumerate(_REPOS)
        for index in range(1, _PRS + 1)
    ]
    _write(backend, PULL_REQUEST_METRICS_SCHEMA, metrics)
    _write(
        backend,
        RELEASE_METRICS_SCHEMA,
        [
            _release_metrics(position, name, offset)
            for offset, (name, _language) in enumerate(_REPOS)
            for position in range(_RELEASES)
        ],
    )
    _write(
        backend,
        PULL_REQUESTS_SCHEMA,
        [
            pull_request_record(index, name, reviewer_count=index % 4)
            for name, _language in _REPOS
            for index in range(1, _PRS + 1)
        ],
    )


def _snapshot(directory: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(directory.glob("*.csv"))}


def test_the_command_writes_the_tables_and_the_charts_and_is_idempotent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = build_app_config(tmp_path)
    data_dir = config.run.data_dir
    _write_inputs(data_dir)
    arguments = ["--config", str(tmp_path / "revarq.toml")]

    assert analyze(arguments) == 0

    tables = _snapshot(data_dir / "analise")
    charts = sorted((data_dir / "graficos").glob("*.png"))
    for prefix in ("piloto_rq1_", "piloto_rq2_", "piloto_rq3_", "piloto_rq4_"):
        assert any(name.startswith(prefix) and content for name, content in tables.items())
        assert any(path.name.startswith(prefix) and path.stat().st_size > 0 for path in charts)
    assert "analyze: 1 completed, 0 skipped, 0 failed" in capsys.readouterr().out

    assert analyze(arguments) == 0
    assert _snapshot(data_dir / "analise") == tables


def test_without_the_consolidated_files_the_command_asks_for_the_metrics(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build_app_config(tmp_path)

    assert analyze(["--config", str(tmp_path / "revarq.toml")]) == 1

    assert "run revarq-compute-metrics first" in capsys.readouterr().err


@pytest.mark.parametrize("adapter", ["csv", "sqlite"])
def test_the_protocol_analyses_run_end_to_end_on_either_backend(
    tmp_path: Path, adapter: str, capsys: pytest.CaptureFixture[str]
) -> None:
    config = build_app_config(tmp_path, adapter=adapter, window_end="2024-12-31")
    with (tmp_path / "revarq.toml").open("a", encoding="utf-8") as handle:
        handle.write("\n[analysis]\nbootstrap_replicates = 30\n")
    backend: StorageBackend = (
        CsvStorageBackend(config.run.data_dir)
        if adapter == "csv"
        else SqliteStorageBackend(config.run.data_dir)
    )
    census = rq3_input(Rq3Scenario(effect=0.3, repos=6, prs_per_repo=20))
    backend.writer(PULL_REQUEST_SAR_SCHEMA, CONSOLIDATED_SUFFIX).overwrite(census.pull_requests)
    backend.writer(PR_EDGES_SCHEMA, CONSOLIDATED_SUFFIX).overwrite(census.pr_edges)
    units = [
        module_window_sar_row(module, window, f"o/r{index:02d}", boundary=window + index)
        for index in range(6)
        for window in range(1, 9)
        for module in ("a", "b")
    ]
    backend.writer(MODULE_WINDOW_SAR_SCHEMA, CONSOLIDATED_SUFFIX).overwrite(units)
    arguments = ["--config", str(tmp_path / "revarq.toml")]

    assert analyze(arguments) == 0

    tables = _snapshot(config.run.data_dir / "analise")
    expected = {
        "rq1_descritivas.csv",
        "rq1_concentracao.csv",
        "rq2_modelos.csv",
        "rq3_principal.csv",
        "rq3_secundarias.csv",
        "rq3_robustez.csv",
        "rq4_principal.csv",
        "rq4_secundarias.csv",
        "rq4_robustez.csv",
        "poder.csv",
        "confiabilidade_sar.csv",
    }
    assert expected <= set(tables)
    assert not [name for name in tables if name.startswith("piloto_")]
    assert b"principal" in tables["rq3_principal.csv"]
    assert "analyze: 1 completed, 0 skipped, 0 failed" in capsys.readouterr().out

    assert analyze(arguments) == 0
    assert _snapshot(config.run.data_dir / "analise") == tables
