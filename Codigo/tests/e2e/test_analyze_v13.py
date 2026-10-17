"""``revarq-analyze`` sobre as tabelas ``_v13``: RQ3 (C1) e RQ4 (C2) com Holm, rótulos e poder."""

import csv
import random
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.study_metrics import (
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    RELIABILITY_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
)
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.cli.analyze import main as analyze
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.study_metrics_records import (
    ModulePairRecord,
    ModuleTotalRecord,
    ReliabilityRecord,
    RepositoryReviewRecord,
    RepositoryWindowRecord,
)
from revarq.factories.container import CONSOLIDATED_SUFFIX
from tests.fakes.app_config_builders import build_app_config

_REPOS = 14


def _module_pairs(rng: random.Random, effect: float) -> list[ModulePairRecord]:
    rows: list[ModulePairRecord] = []
    for index in range(_REPOS):
        repo = RepoId.from_full_name(f"o/r{index:02d}")
        language = Language.PYTHON if index % 2 else Language.TYPESCRIPT
        for module in ("a", "b", "c"):
            for pair in range(1, 14):
                residual = rng.uniform(-0.3, 0.3)
                changed = rng.random() < 0.5 - effect * residual
                churn = rng.randint(1, 6) if changed else 0
                rows.append(
                    ModulePairRecord(
                        repo,
                        language,
                        module,
                        pair,
                        4,
                        0.5,
                        0.5,
                        residual,
                        rng.randint(2, 30),
                        churn,
                        churn,
                        0.5,
                        0.5,
                        None,
                    )
                )
    return rows


def _windows(rng: random.Random, effect: float) -> list[RepositoryWindowRecord]:
    rows: list[RepositoryWindowRecord] = []
    for index in range(_REPOS):
        repo = RepoId.from_full_name(f"o/r{index:02d}")
        language = Language.PYTHON if index % 2 else Language.TYPESCRIPT
        for window in range(1, 14):
            x = rng.uniform(-0.3, 0.3)
            growth = effect * x + rng.gauss(0, 0.05) if window < 13 else None
            rows.append(
                RepositoryWindowRecord(
                    repo,
                    language,
                    window,
                    rng.randint(12, 20),
                    12,
                    x,
                    True,
                    rng.randint(10, 40),
                    growth,
                )
            )
    return rows


def _repositories(rng: random.Random) -> list[RepositoryReviewRecord]:
    rows: list[RepositoryReviewRecord] = []
    for index in range(_REPOS):
        loc = rng.randint(2_000, 400_000)
        rows.append(
            RepositoryReviewRecord(
                RepoId.from_full_name(f"o/r{index:02d}"),
                Language.PYTHON if index % 2 else Language.TYPESCRIPT,
                40 + index,
                30,
                min(1.0, 0.3 + loc / 600_000),
                rng.uniform(1, 40),
                rng.uniform(1, 3),
                rng.randint(1, 9),
                loc,
                rng.uniform(1, 12),
                index % 3 != 0,
                rng.randint(5, 80),
            )
        )
    return rows


def _module_totals(rng: random.Random) -> list[ModuleTotalRecord]:
    rows: list[ModuleTotalRecord] = []
    for index in range(_REPOS):
        for module in range(10):
            sar = rng.uniform(0.1, 0.9)
            rows.append(
                ModuleTotalRecord(
                    RepoId.from_full_name(f"o/r{index:02d}"),
                    Language.PYTHON if index % 2 else Language.TYPESCRIPT,
                    f"m{module}",
                    12,
                    sar,
                    sar,
                    min(1.0, max(0.0, 1 - sar + rng.uniform(-0.1, 0.1))),
                    rng.randint(1, 20),
                    rng.randint(2, 40),
                )
            )
    return rows


def _run(tmp_path: Path, adapter: str, *, reliability: float) -> tuple[Path, int]:
    config = build_app_config(tmp_path, adapter=adapter, window_end="2026-10-23")
    with (tmp_path / "revarq.toml").open("a", encoding="utf-8") as handle:
        handle.write("\n[analysis]\nbootstrap_replicates = 30\n")
    backend: Any = (
        CsvStorageBackend(config.run.data_dir)
        if adapter == "csv"
        else SqliteStorageBackend(config.run.data_dir)
    )
    rng = random.Random(7)
    suffix = CONSOLIDATED_SUFFIX
    backend.writer(MODULE_PAIR_SCHEMA, suffix).overwrite(_module_pairs(rng, 1.5))
    backend.writer(REPOSITORY_WINDOW_SCHEMA, suffix).overwrite(_windows(rng, -0.6))
    backend.writer(REPOSITORY_REVIEW_SCHEMA, suffix).overwrite(_repositories(rng))
    backend.writer(MODULE_TOTAL_SCHEMA, suffix).overwrite(_module_totals(rng))
    verdict = "confirmatoria" if reliability >= 0.5 else "exploratoria"
    backend.writer(RELIABILITY_SCHEMA, suffix).overwrite(
        [ReliabilityRecord("rq4", 100, 1000, 0.3, 10.0, reliability, verdict)]
    )
    code = analyze(["--config", str(tmp_path / "revarq.toml")])
    return config.run.data_dir / "analise", code


def _table(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.mark.parametrize("adapter", ["csv", "sqlite"])
def test_the_confirmatory_tests_are_written_with_holm_and_a_label(
    tmp_path: Path, adapter: str
) -> None:
    folder, _ = _run(tmp_path, adapter, reliability=0.8)

    rq3 = _table(folder / "rq3_v13_principal.csv")
    assert {row["termo"] for row in rq3} >= {"sar_residual", "log_arquivos"}
    assert all(row["classe"] == "principal" for row in rq3)
    assert (folder / "rq3_v13_secundarias.csv").exists()
    assert (folder / "rq3_v13_robustez.csv").exists()
    rq4 = _table(folder / "rq4_v13_principal.csv")
    assert any(row["termo"] == "x_k" for row in rq4)
    confirmatory = {row["rq"]: row for row in _table(folder / "confirmatorias_v13.csv")}
    assert set(confirmatory) == {"rq3", "rq4"}
    for row in confirmatory.values():
        assert row["classe"] == "principal"
        assert float(row["p_holm"]) >= float(row["p"])
        assert row["rotulo"] in {"apoiada", "contraria", "nulo_informativo", "inconclusiva"}
    wild = [r for r in rq3 if r["modelo"] == "parte_a_wild_bootstrap"]
    assert len(wild) == 1  # 14 repositórios: menos de 50
    assert float(confirmatory["rq3"]["p"]) == pytest.approx(float(wild[0]["p"]))
    assert float(confirmatory["rq3"]["estimativa"]) < 0  # mais revisão, menos mudança
    assert float(confirmatory["rq4"]["estimativa"]) < 0
    assert {row["rq"] for row in _table(folder / "poder_v13.csv")} == {"rq3", "rq4"}


def test_low_reliability_demotes_the_rq4_and_leaves_holm_with_one_test(tmp_path: Path) -> None:
    folder, _ = _run(tmp_path, "csv", reliability=0.2)

    confirmatory = {row["rq"]: row for row in _table(folder / "confirmatorias_v13.csv")}
    assert confirmatory["rq4"]["classe"] == "exploratoria"
    assert confirmatory["rq4"]["rotulo"] == ""
    assert confirmatory["rq4"]["p_holm"] == ""
    assert confirmatory["rq3"]["p_holm"] == confirmatory["rq3"]["p"]  # Holm com um teste só
    assert all(row["classe"] == "exploratoria" for row in _table(folder / "rq4_v13_principal.csv"))


def test_without_the_v13_tables_the_analyses_are_skipped_quietly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build_app_config(tmp_path, window_end="2026-10-23")

    analyze(["--config", str(tmp_path / "revarq.toml")])

    output = capsys.readouterr()
    assert "rq3_v13" not in output.err
    assert "rq4_v13" not in output.err


def test_rq1_and_rq2_are_exploratory_and_come_from_the_v13_tables(tmp_path: Path) -> None:
    folder, _ = _run(tmp_path, "csv", reliability=0.8)

    descriptive = _table(folder / "rq1_v13_descritivas.csv")
    assert {row["metrica"] for row in descriptive} == {
        "dr",
        "ti_horas",
        "ar",
        "nr",
        "nr_por_100_prs",
        "sem_revisao_por_repo",
        "sem_revisao_agregada",
    }
    associations = _table(folder / "rq1_v13_associacoes.csv")
    assert {row["conjunto"] for row in associations} == {"principal", "a1_30"}
    assert {row["caracteristica"] for row in associations} >= {"log_linhas_producao", "tem_ci"}
    assert all(row["classe"] == "exploratoria" for row in associations)
    principal = [r for r in associations if r["conjunto"] == "principal" and r["p"]]
    assert principal
    assert all(float(r["q_bh"]) >= float(r["p"]) for r in principal)  # BH só sobe o p
    dr_loc = next(
        r
        for r in associations
        if r["conjunto"] == "principal"
        and r["metrica"] == "dr"
        and r["caracteristica"] == "log_linhas_producao"
    )
    assert float(dr_loc["rho"]) > 0.5  # o DR foi construído crescente no tamanho

    per_repo = _table(folder / "rq2_v13_por_repositorio.csv")
    assert {row["medida"] for row in per_repo} == {
        "instabilidade_i",
        "fronteira_b",
        "instabilidade_i_parcial",
    }
    meta = {(r["medida"], r["escopo"]): r for r in _table(folder / "rq2_v13_meta.csv")}
    pooled = meta[("instabilidade_i", "geral")]
    assert pooled["n_repositorios"] == str(_REPOS)
    assert float(pooled["rho"]) < -0.5  # I foi construída decrescente no SAR
