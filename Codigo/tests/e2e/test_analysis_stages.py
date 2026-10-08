"""A análise nova de ponta a ponta: ``consolidate``, ``compute-metrics`` e ``analyze``.

Duas partes, ambas com o ``Container`` real e sem rede, sem token e sem espera.

1. O mundo do Plano 10 (git real, PRs falsos). Depois das etapas da medição roda ``consolidate``,
   ``compute-metrics`` (que grava ``metricas_pr_sar`` e ``metricas_modulo_janela``) e ``analyze``
   com ``[study]`` e ``[analysis]`` (30 reamostragens), em csv e sqlite, com ``jobs`` 1 e 4. As
   saídas de ``analise/`` e as tabelas de métricas exportadas são iguais byte a byte entre as
   variantes. O mundo é minúsculo (um repositório por linguagem, 21 PRs), então os modelos
   devolvem ``status`` diferente de ``ok``; o teste confere que a análise termina, que cada
   arquivo existe com as colunas e a ``classe``, que o ``status`` é explícito e que as saídas do
   piloto (``piloto_*``, ``exploratoria_piloto``) existem, pois o ΔI do piloto também foi
   calculado.
2. Um consolidado sintético montado direto nas tabelas (sem git), com repositórios, PRs e
   módulos x janelas suficientes para o RQ3 e o RQ4 ajustarem: o efeito injetado é recuperado,
   com o sinal certo, nas linhas ``principal``.

Não cobre: o conteúdo numérico dos modelos no mundo do git (pequeno demais para ajustar), a
escala real do bootstrap (2.000 reamostragens) e os gráficos byte a byte.
"""

import csv
import io
from itertools import product
from pathlib import Path
from typing import Final

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.cli.analyze import main as analyze
from revarq.domain.models.language import Language
from revarq.factories.container import CONSOLIDATED_SUFFIX
from tests.e2e.measurement_run import STAGES, MeasurementRun
from tests.e2e.measurement_world import Template, build_template
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.git_repository import needs_git
from tests.fakes.rq3_scenarios import Rq3Scenario, rq3_input
from tests.fakes.rq4_scenarios import Rq4Scenario, rq4_input

type Table = tuple[list[str], list[dict[str, str]]]

pytestmark = needs_git

_PRINCIPAL: Final = "principal"
_EXPLORATORY: Final = "exploratoria"
_PILOT: Final = "exploratoria_piloto"
_VARIANTS: Final = {
    Language.PYTHON: tuple(product(("csv", "sqlite"), (1, 4))),
    Language.TYPESCRIPT: (("csv", 1), ("sqlite", 4)),
}
_REGRESSION_EXTRAS: Final = ("efeito_padronizado", "bootstrap_dp", "bootstrap_status")
_REGRESSION: Final = (
    "modelo",
    "termo",
    "coeficiente",
    "erro_padrao_agrupado",
    "erro_padrao_classico",
    "p",
    "n",
    "n_repos",
    "status",
    "classe",
)
_MIXED: Final = ("modelo", "termo", "coeficiente", "erro_padrao", "p", "n", "n_repos", "status")
_PROTOCOL_TABLES: Final[dict[str, tuple[str, ...]]] = {
    "rq1_descritivas": ("populacao", "nivel", "escopo", "metrica", "n", "media", "classe"),
    "rq1_concentracao": ("populacao", "nivel", "n_prs", "prs_top20", "fracao_sar_top20", "classe"),
    "rq2_arestas_por_janela": ("repo_id", "linguagem", "janela", "arestas_entre", "classe"),
    "rq2_modelos": ("linguagem", "modelo", "status", "n", "aic", "bic", "classe"),
    "rq2_comparacao": ("linguagem", "estatistica_lrt", "p_lrt", "classe"),
    "rq2_tendencia_por_repo": ("repo_id", "n", "tau", "p", "tendencia", "classe"),
    "rq2_resumo_linguagem": ("linguagem", "repos", "crescente", "decrescente", "classe"),
    "rq3_principal": (*_REGRESSION, *_REGRESSION_EXTRAS),
    "rq3_secundarias": _REGRESSION,
    "rq3_robustez": _REGRESSION,
    "rq4_principal": (*_MIXED, "n_modulos", "classe", *_REGRESSION_EXTRAS),
    "rq4_secundarias": (*_MIXED, "n_modulos", "classe"),
    "rq4_robustez": (*_MIXED, "n_modulos", "classe"),
    "poder": (
        "rq",
        "teste",
        "status_modelo",
        "n_efetivo_kish",
        "g10",
        "efeito_observado",
        "classe",
    ),
    "confiabilidade_sar": ("escopo", "n_unidades", "status", "split_half_r", "g8", "classe"),
}
_PILOT_TABLES: Final = (
    "piloto_rq1_descritivas",
    "piloto_rq1_concentracao",
    "piloto_rq2_asi_por_release",
    "piloto_rq2_resumo_linguagem",
    "piloto_rq2_tendencia_por_repo",
    "piloto_rq3_correlacao",
    "piloto_rq3_regressao",
    "piloto_rq4_correlacao",
    "piloto_rq4_regressao",
)
_PRINCIPAL_TABLES: Final = frozenset({"rq3_principal", "rq4_principal", "poder"})
_STATUSES: Final = frozenset(
    {
        "ok",
        "not_converged",
        "separation",
        "singular",
        "single_cluster",
        "single_group",
        "rank_deficient",
        "insufficient_data",
        "insufficient_units",
    }
)
_BOOTSTRAP_STATUSES: Final = frozenset({"", "ok", "single_cluster", "unstable"})
_CHARTS: Final = (
    "rq1_hist_sar",
    "rq2_arestas_linhas",
    "rq3_sar_residual_churn",
    "rq4_sar_encolhido_crescimento",
)


def _parse(data: bytes) -> Table:
    reader = csv.DictReader(io.StringIO(data.decode("utf-8"), newline=""))
    return list(reader.fieldnames or []), list(reader)


def _tables(directory: Path) -> dict[str, bytes]:
    return {path.stem: path.read_bytes() for path in sorted(directory.glob("*.csv"))}


# --- parte 1: o mundo com git ---------------------------------------------------------------


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    return build_template(tmp_path_factory.mktemp("origins"))


@pytest.fixture(scope="module", params=tuple(_VARIANTS), ids=lambda language: language.value)
def language(request: pytest.FixtureRequest) -> Language:
    return request.param  # type: ignore[no-any-return]


@pytest.fixture(scope="module")
def runs(
    template: Template, language: Language, tmp_path_factory: pytest.TempPathFactory
) -> dict[tuple[str, int], MeasurementRun]:
    """A medição inteira e depois a análise, em cada variante (adaptador x jobs)."""
    base = tmp_path_factory.mktemp(f"analysis-{language.value}")
    result: dict[tuple[str, int], MeasurementRun] = {}
    for adapter, jobs in _VARIANTS[language]:
        run = MeasurementRun(base / f"{adapter}-{jobs}", adapter, template, language)
        assert run.chain("--jobs", str(jobs)) == [0] * len(STAGES)
        assert run.analysis_chain("--jobs", str(jobs)) == [0, 0, 0]
        run.export()
        result[(adapter, jobs)] = run
    return result


@pytest.fixture
def reference(runs: dict[tuple[str, int], MeasurementRun]) -> MeasurementRun:
    return runs[("csv", 1)]


def _analysis_tables(run: MeasurementRun) -> dict[str, Table]:
    return {name: _parse(data) for name, data in _tables(run.data_dir / "analise").items()}


def _metric_exports(run: MeasurementRun) -> dict[str, bytes]:
    return {name: data for name, data in run.exported().items() if name.startswith("metricas_")}


def test_every_protocol_table_exists_with_its_columns_and_a_class(
    reference: MeasurementRun,
) -> None:
    found = _analysis_tables(reference)

    for name, columns in _PROTOCOL_TABLES.items():
        assert set(columns) <= set(found[name][0]), name
    for name in (*_PROTOCOL_TABLES, *_PILOT_TABLES):
        assert "classe" in found[name][0], name


def test_the_class_column_marks_only_the_main_tests_and_their_gates_as_principal(
    reference: MeasurementRun,
) -> None:
    found = _analysis_tables(reference)

    for name, (_, rows) in found.items():
        classes = {row["classe"] for row in rows}
        if name.startswith("piloto_"):
            assert classes <= {_PILOT}, name
        elif name in _PRINCIPAL_TABLES:
            assert classes == {_PRINCIPAL}, name
        elif name == "confiabilidade_sar":
            assert classes == {_PRINCIPAL, _EXPLORATORY}, name
        else:
            assert classes <= {_EXPLORATORY}, name


def test_every_model_reports_an_explicit_status_and_no_exception_escapes(
    reference: MeasurementRun,
) -> None:
    for name, (header, rows) in _analysis_tables(reference).items():
        if name.startswith("piloto_") or "status" not in header:
            continue
        assert rows, name
        for row in rows:
            assert row["status"] in _STATUSES, (name, row["status"])
            assert row.get("bootstrap_status", "") in _BOOTSTRAP_STATUSES, name


def test_the_world_is_too_small_to_fit_so_the_main_tests_say_why(
    reference: MeasurementRun,
) -> None:
    tables = _analysis_tables(reference)

    for name in ("rq3_principal", "rq4_principal"):
        (row,) = tables[name][1]
        assert row["status"] != "ok", name
        assert row["mensagem"], name
        assert (row["coeficiente"], row["p"]) == ("", ""), name
    assert {row["rq"] for row in tables["poder"][1]} == {"rq3", "rq4"}
    assert {row["g10"] for row in tables["poder"][1]} == {"indeterminado"}


def test_the_pilot_outputs_exist_next_to_the_protocol_ones(reference: MeasurementRun) -> None:
    folder = reference.data_dir / "analise"

    for name in _PILOT_TABLES:
        assert (folder / f"{name}.csv").stat().st_size > 0, name
    charts = {path.stem for path in (reference.data_dir / "graficos").glob("*.png")}
    assert set(_CHARTS) <= charts
    assert any(name.startswith("piloto_") for name in charts)


def test_the_new_metric_tables_hold_the_main_population(reference: MeasurementRun) -> None:
    exported = reference.exported()

    _, prs = _parse(exported["metricas_pr_sar_consolidado.csv"])
    _, windows = _parse(exported["metricas_modulo_janela_consolidado.csv"])
    assert len(prs) == 20  # os 21 PRs, menos o que não tem arquivo de produção
    assert {row["janela_fixa"] for row in prs} <= {"1", "2", "3", "4"}
    assert windows


def test_the_analysis_and_the_metric_tables_are_equal_byte_for_byte_in_every_variant(
    runs: dict[tuple[str, int], MeasurementRun],
) -> None:
    reference = runs[("csv", 1)]
    expected = _tables(reference.data_dir / "analise")
    exported = _metric_exports(reference)

    assert {"rq3_principal", "poder", "piloto_rq1_descritivas"} <= set(expected)
    assert "metricas_pr_sar_consolidado.csv" in exported
    for key, run in runs.items():
        assert _tables(run.data_dir / "analise") == expected, key
        assert _metric_exports(run) == exported, key


def test_running_the_analysis_again_changes_nothing(reference: MeasurementRun) -> None:
    before = _tables(reference.data_dir / "analise")
    exported = _metric_exports(reference)

    assert reference.analysis_chain() == [0, 0, 0]
    reference.export()

    assert _tables(reference.data_dir / "analise") == before
    assert _metric_exports(reference) == exported


# --- parte 2: consolidado sintético com efeito conhecido --------------------------------------

_REPOS: Final = 16


def _backend(adapter: str, data_dir: Path) -> StorageBackend:
    if adapter == "csv":
        return CsvStorageBackend(data_dir)
    return SqliteStorageBackend(data_dir)


def _synthetic(tmp_path: Path, adapter: str, effect: float) -> dict[str, Table]:
    """Escreve os consolidados com o efeito injetado, roda ``analyze`` e lê ``analise/``."""
    config = build_app_config(tmp_path, adapter=adapter, window_end="2024-12-31")
    with (tmp_path / "revarq.toml").open("a", encoding="utf-8") as handle:
        handle.write("\n[analysis]\nbootstrap_replicates = 30\n")
    census = rq3_input(Rq3Scenario(effect=effect, repos=_REPOS, prs_per_repo=25))
    units = rq4_input(Rq4Scenario(effect=effect, repos=_REPOS, modules=3, windows=8))
    backend = _backend(adapter, config.run.data_dir)
    backend.writer(PULL_REQUEST_SAR_SCHEMA, CONSOLIDATED_SUFFIX).overwrite(census.pull_requests)
    backend.writer(PR_EDGES_SCHEMA, CONSOLIDATED_SUFFIX).overwrite(census.pr_edges)
    backend.writer(MODULE_WINDOW_SAR_SCHEMA, CONSOLIDATED_SUFFIX).overwrite(units.module_windows)

    assert analyze(["--config", str(tmp_path / "revarq.toml")]) == 0

    written = _tables(config.run.data_dir / "analise")
    return {name: _parse(data) for name, data in written.items()}


@pytest.fixture(
    scope="module",
    params=(("csv", 0.5), ("sqlite", -0.5)),
    ids=("csv-positive", "sqlite-negative"),
)
def injected(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> tuple[float, dict[str, Table]]:
    adapter, effect = request.param
    return effect, _synthetic(tmp_path_factory.mktemp(f"synthetic-{adapter}"), adapter, effect)


def _row(table: Table, **where: str) -> dict[str, str]:
    (found,) = [row for row in table[1] if all(row[key] == value for key, value in where.items())]
    return found


def test_the_rq3_main_row_recovers_the_injected_effect_and_its_sign(
    injected: tuple[float, dict[str, Table]],
) -> None:
    effect, tables = injected

    row = _row(tables["rq3_principal"], modelo="principal", termo="sar_residual")
    assert row["status"] == "ok"
    assert row["classe"] == _PRINCIPAL
    assert row["n_repos"] == str(_REPOS)
    assert float(row["coeficiente"]) == pytest.approx(effect, abs=0.15)
    assert float(row["efeito_padronizado"]) * effect > 0
    assert row["bootstrap_status"] == "ok"
    assert float(row["bootstrap_ic_baixo"]) < float(row["coeficiente"])
    assert float(row["coeficiente"]) < float(row["bootstrap_ic_alto"])


def test_the_rq4_main_row_recovers_the_injected_effect_and_its_sign(
    injected: tuple[float, dict[str, Table]],
) -> None:
    effect, tables = injected

    row = _row(tables["rq4_principal"], modelo="principal", termo="sar_encolhido")
    assert row["status"] in {"ok", "singular"}
    assert row["classe"] == _PRINCIPAL
    assert row["n_repos"] == str(_REPOS)
    assert float(row["coeficiente"]) == pytest.approx(effect, abs=0.15)
    assert float(row["efeito_padronizado"]) * effect > 0
    assert row["bootstrap_status"] == "ok"


def test_power_and_reliability_are_reported_for_the_two_main_tests(
    injected: tuple[float, dict[str, Table]],
) -> None:
    effect, tables = injected

    power = {row["rq"]: row for row in tables["poder"][1]}
    assert set(power) == {"rq3", "rq4"}
    for row in power.values():
        assert row["classe"] == _PRINCIPAL
        assert row["status_modelo"] in {"ok", "singular"}
        assert float(row["efeito_observado"]) * effect > 0
        assert 0 < float(row["rho_min_80_kish"]) < float(row["rho_min_90_kish"]) < 1
    general = _row(tables["confiabilidade_sar"], escopo="geral")
    assert general["classe"] == _PRINCIPAL
    assert general["g8"] in {"ok", "abaixo do corte", "indeterminado"}


def test_no_pilot_table_is_written_without_the_pilot_metrics(
    injected: tuple[float, dict[str, Table]],
) -> None:
    _, tables = injected

    assert not [name for name in tables if name.startswith("piloto_")]


# --- o caminho legado, sem [study] --------------------------------------------------------------


def test_without_study_only_the_pilot_runs_and_writes_the_same_pilot_tables(
    template: Template,
    language: Language,
    tmp_path: Path,
    runs: dict[tuple[str, int], MeasurementRun],
) -> None:
    run = MeasurementRun(tmp_path / "legacy", "csv", template, language)
    assert run.chain() == [0] * len(STAGES)
    text = run.config_file.read_text(encoding="utf-8")
    run.config_file.write_text(text.split("\n[study]")[0] + "\n", encoding="utf-8")

    assert run.analysis_chain() == [0, 0, 0]

    legacy = _tables(run.data_dir / "analise")
    assert not [name for name in legacy if name.startswith("rq")]
    assert not (run.data_dir / "exportacao" / "metricas_pr_sar_consolidado.csv").exists()
    with_study = _tables(runs[("csv", 1)].data_dir / "analise")
    pilot = {name: data for name, data in with_study.items() if name.startswith("piloto_")}
    assert set(legacy) == set(pilot)
    assert legacy == pilot
