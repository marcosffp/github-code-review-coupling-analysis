"""A medição nova de ponta a ponta: janelas fixas, módulos, arestas por snapshot e por PR.

Um repositório git sintético por linguagem (Python com quatro módulos e TypeScript com um
workspace de três pacotes, ver ``tests/fakes/measurement_steps.py``), criado em ``tmp_path``, com
21 PRs em quatro janelas fixas de 30 dias: PRs que adicionam e removem imports entre módulos, PRs
só de imports dentro de um módulo, uma renomeação, um PR que cria um módulo, um PR sem arquivo de
produção e um PR com 100 arquivos. A fonte de PRs, a de releases e a de commits por janela são
falsas e apontam para os commits reais.

Roda, com o ``Container`` real, ``collect-snapshots``, ``define-modules``,
``extract-snapshot-edges``, ``extract-pr-edges``, ``aggregate-module-windows``,
``validate-diff-local``, ``validate`` e ``revarq-export-csv`` (e, antes, as etapas que a coleta e as
regras de validação antigas exigem), com ``jobs=1`` e ``jobs=4``, em csv e sqlite: quatro execuções
por linguagem, e os CSVs exportados são iguais byte a byte. A única exceção documentada é a coluna
``tempo_ms`` de ``pr_arestas``, que mede tempo de relógio.

Os valores esperados de cada PR (``churn_total``, ``churn_entre``, ``churn_intra``,
``delta_fronteira``, arquivos de produção, módulos tocados, marcas), os de ``b`` e do crescimento
por módulo e janela, e as arestas de cada snapshot foram calculados à mão a partir dos textos dos
commits, antes de rodar o código.

Também confere a retomada depois de uma falha injetada no meio de ``extract-pr-edges`` (sem
refazer os PRs gravados, contando os pedidos ao extrator), ``--force`` e ``--only``.

Não cobre: grimp, dependency-cruiser e Node/TypeScript reais (os extratores são os de referência
dos testes, com os resolvedores do domínio e um listador de imports por regex); o GitHub real; a
rede e o token. ``--only`` só distingue repositórios com mais de um por integrante, e um integrante
tem uma única linguagem neste mundo (um repositório), então ele é conferido com o repositório
presente e com um ausente.
"""

import csv
import io
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Final

import pytest

from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.cli.extract_pr_edges import main as extract_pr_edges
from revarq.cli.validate import main as validate
from revarq.config.loader import load_config
from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.default_rules import default_validation_rules
from revarq.domain.validation.validation_report import validate as run_rules
from tests.e2e.measurement_run import STAGES, MeasurementRun
from tests.e2e.measurement_world import PY_REPO, TS_REPO, Template, build_template
from tests.fakes.git_repository import needs_git

pytestmark = needs_git

_LANGUAGES: Final = (Language.PYTHON, Language.TYPESCRIPT)
_REPOS: Final = {Language.PYTHON: PY_REPO, Language.TYPESCRIPT: TS_REPO}
_VARIANTS: Final = tuple(product(("csv", "sqlite"), (1, 4)))
_RULE_COUNT: Final = 21
_TIME_COLUMNS: Final = {"pr_arestas": ("tempo_ms",)}
_SUMMARIES: Final = ("diff_local_resumo", "extratibilidade")


# --- valores esperados, calculados à mão --------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Pr:
    """Respostas esperadas de um PR: total, entre, intra, delta, arquivos e módulos tocados."""

    total: int
    between: int
    within: int
    delta: int
    files: int
    modules: tuple[str, ...]
    creates: bool = False
    large: bool = False
    unresolved: int = 0


_NO_PRODUCTION: Final = _Pr(0, 0, 0, 0, 0, ())


def _noop(module: str, *, unresolved: int = 0) -> _Pr:
    """Um arquivo de produção alterado, sem mudança de import."""
    return _Pr(0, 0, 0, 0, 1, (module,), unresolved=unresolved)


_API, _CORE, _DB, _CACHE = "pyapp.api", "core", "pyapp.db", "pyapp.cache"
_PY_PRS: Final[dict[int, _Pr]] = {
    1: _Pr(1, 1, 0, 1, 1, (_API,)),  # views passa a importar db.models
    2: _noop(_CORE),
    3: _Pr(1, 0, 1, 0, 1, (_DB,)),  # models importa helpers: só dentro de db
    4: _noop(_DB),
    5: _Pr(1, 1, 0, -1, 1, (_API,)),  # views deixa de importar db.models
    6: _Pr(2, 1, 1, 1, 1, (_API,)),  # arquivo novo: um import para core, um para views
    7: _NO_PRODUCTION,  # só tests/test_core.py
    8: _Pr(4, 2, 2, 0, 1, (_API,)),  # renomeação: 2 arestas saem e 2 entram
    9: _Pr(2, 1, 1, -1, 1, (_API,)),  # o arquivo some: saem 2 arestas
    10: _noop(_CORE),
    11: _Pr(2, 0, 2, 0, 2, (_DB,)),  # só dentro de db: helpers->models entra, models->helpers sai
    12: _Pr(1, 1, 0, 1, 2, (_CACHE,), creates=True),  # cria o módulo cache
    13: _noop(_CORE),
    14: _Pr(1, 1, 0, 1, 1, (_API,)),
    15: _Pr(1, 1, 0, 1, 1, (_CORE,)),
    16: _noop(_CORE),
    17: _Pr(1, 1, 0, 1, 1, (_API,)),
    18: _Pr(1, 1, 0, -1, 1, (_CACHE,)),
    19: _noop(_CORE),
    20: _noop(_CORE),
    21: _Pr(2, 1, 1, 1, 100, (_DB,), large=True),  # 100 arquivos novos, dois com import
}
_UI, _TS_CORE, _TS_CACHE = "packages/ui", "packages/core", "packages/cache"
_TS_PRS: Final[dict[int, _Pr]] = {
    1: _Pr(1, 1, 0, 1, 1, (_UI,)),
    2: _noop(_TS_CORE),
    3: _Pr(1, 0, 1, 0, 1, (_UI,)),
    4: _noop(_UI),
    5: _Pr(1, 1, 0, -1, 1, (_UI,)),
    6: _Pr(2, 1, 1, 1, 1, (_UI,)),
    7: _NO_PRODUCTION,
    8: _Pr(4, 2, 2, 0, 1, (_UI,)),
    9: _Pr(2, 1, 1, -1, 1, (_UI,)),
    10: _noop(_TS_CORE),
    11: _Pr(2, 0, 2, 0, 2, (_UI,)),
    12: _Pr(1, 1, 0, 1, 1, (_TS_CACHE,), creates=True),  # package.json não é de produção
    13: _noop(_TS_CORE),
    14: _Pr(1, 1, 0, 1, 1, (_UI,)),
    15: _Pr(1, 1, 0, 1, 1, (_TS_CORE,)),
    16: _noop(_TS_CORE),
    17: _Pr(1, 1, 0, 1, 1, (_UI,)),
    18: _Pr(1, 1, 0, -1, 1, (_TS_CACHE,)),
    19: _noop(_UI, unresolved=1),  # import 'react': externo, não vira aresta
    20: _noop(_TS_CORE),
    21: _Pr(2, 1, 1, 1, 100, (_UI,), large=True),
}
_PRS: Final = {Language.PYTHON: _PY_PRS, Language.TYPESCRIPT: _TS_PRS}
_WINDOW_OF_PR: Final = {
    **dict.fromkeys(range(1, 5), 1),
    **dict.fromkeys(range(5, 11), 2),
    **dict.fromkeys(range(11, 15), 3),
    **dict.fromkeys(range(15, 22), 4),
}
_RELEASE_WINDOW_OF_PR: Final = {
    **dict.fromkeys(range(1, 5), 1),
    **dict.fromkeys(range(5, 8), 2),
    **dict.fromkeys(range(8, 13), 3),
    **dict.fromkeys(range(13, 18), 4),
    **dict.fromkeys(range(18, 22), 5),
}
_PRS_IN_WINDOW: Final = {1: (4, 4), 2: (6, 5), 3: (4, 4), 4: (7, 7)}  # (todos, com status ok)


@dataclass(frozen=True, slots=True)
class _Boundary:
    """``b`` do módulo nas janelas 1 a 4, os PRs ok que o tocam em cada uma e o crescimento."""

    b: tuple[int, int, int, int]
    touching: tuple[int, int, int, int]
    relative: tuple[float | None, float | None, float | None]  # janelas 2, 3 e 4


_PY_BOUNDARY: Final = {
    "core": _Boundary((0, 0, 1, 2), (1, 1, 1, 4), (None, None, 1.0)),
    "pyapp.api": _Boundary((1, 0, 1, 3), (1, 4, 1, 1), (-1.0, None, 2.0)),
    "pyapp.cache": _Boundary((0, 0, 2, 1), (0, 0, 1, 1), (None, None, -0.5)),
    "pyapp.db": _Boundary((1, 0, 0, 2), (2, 0, 1, 1), (-1.0, None, None)),
}
_TS_BOUNDARY: Final = {
    "packages/core": _Boundary((1, 0, 1, 3), (1, 1, 1, 3), (-1.0, None, 2.0)),
    "packages/ui": _Boundary((1, 0, 1, 4), (3, 4, 2, 3), (-1.0, None, 3.0)),
    "packages/cache": _Boundary((0, 0, 2, 1), (0, 0, 1, 1), (None, None, -0.5)),
}
_BOUNDARY: Final = {Language.PYTHON: _PY_BOUNDARY, Language.TYPESCRIPT: _TS_BOUNDARY}

_PYAPP: Final = "src/pyapp"
_PY_EDGES: Final[dict[int, set[tuple[str, str, str]]]] = {
    1: {
        (f"{_PYAPP}/api/views.py", f"{_PYAPP}/db/models.py", "entre"),
        (f"{_PYAPP}/db/models.py", f"{_PYAPP}/db/helpers.py", "intra"),
    },
    2: {(f"{_PYAPP}/db/models.py", f"{_PYAPP}/db/helpers.py", "intra")},
    3: {
        (f"{_PYAPP}/db/helpers.py", f"{_PYAPP}/db/models.py", "intra"),
        (f"{_PYAPP}/cache/store.py", f"{_PYAPP}/core.py", "entre"),
        (f"{_PYAPP}/api/views.py", f"{_PYAPP}/cache/store.py", "entre"),
    },
    4: {
        (f"{_PYAPP}/db/helpers.py", f"{_PYAPP}/db/models.py", "intra"),
        (f"{_PYAPP}/api/views.py", f"{_PYAPP}/cache/store.py", "entre"),
        (f"{_PYAPP}/api/views.py", f"{_PYAPP}/db/models.py", "entre"),
        (f"{_PYAPP}/core.py", f"{_PYAPP}/api/views.py", "entre"),
        (f"{_PYAPP}/db/gen_000.py", f"{_PYAPP}/core.py", "entre"),
        (f"{_PYAPP}/db/gen_001.py", f"{_PYAPP}/db/models.py", "intra"),
    },
}
_UI_SRC, _CORE_SRC, _CACHE_SRC = "packages/ui/src", "packages/core/src", "packages/cache/src"
_TS_EDGES: Final[dict[int, set[tuple[str, str, str]]]] = {
    1: {
        (f"{_UI_SRC}/button.ts", f"{_CORE_SRC}/index.ts", "entre"),
        (f"{_UI_SRC}/button.ts", f"{_UI_SRC}/index.ts", "intra"),
    },
    2: {(f"{_UI_SRC}/button.ts", f"{_UI_SRC}/index.ts", "intra")},
    3: {
        (f"{_UI_SRC}/index.ts", f"{_UI_SRC}/button.ts", "intra"),
        (f"{_CACHE_SRC}/index.ts", f"{_CORE_SRC}/index.ts", "entre"),
        (f"{_UI_SRC}/index.ts", f"{_CACHE_SRC}/index.ts", "entre"),
    },
    4: {
        (f"{_UI_SRC}/button.ts", f"{_CORE_SRC}/index.ts", "entre"),
        (f"{_UI_SRC}/index.ts", f"{_UI_SRC}/button.ts", "intra"),
        (f"{_UI_SRC}/index.ts", f"{_CACHE_SRC}/index.ts", "entre"),
        (f"{_CORE_SRC}/graph.ts", f"{_UI_SRC}/index.ts", "entre"),
        (f"{_UI_SRC}/gen/gen_000.ts", f"{_CORE_SRC}/index.ts", "entre"),
        (f"{_UI_SRC}/gen/gen_001.ts", f"{_UI_SRC}/button.ts", "intra"),
    },
}
_EDGES: Final = {Language.PYTHON: _PY_EDGES, Language.TYPESCRIPT: _TS_EDGES}
_UNRESOLVED: Final = {Language.PYTHON: {}, Language.TYPESCRIPT: {(4, "externo"): (1, ("react",))}}


# --- as execuções -------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    return build_template(tmp_path_factory.mktemp("origins"))


def _new(directory: Path, template: Template, language: Language, adapter: str) -> MeasurementRun:
    return MeasurementRun(directory, adapter, template, language)


@pytest.fixture(scope="module", params=_LANGUAGES, ids=lambda language: language.value)
def language(request: pytest.FixtureRequest) -> Language:
    return request.param  # type: ignore[no-any-return]


@pytest.fixture(scope="module")
def runs(
    template: Template, language: Language, tmp_path_factory: pytest.TempPathFactory
) -> dict[tuple[str, int], MeasurementRun]:
    """As quatro execuções completas (adaptador x jobs), com as etapas em ordem e exportadas."""
    base = tmp_path_factory.mktemp(f"runs-{language.value}")
    result: dict[tuple[str, int], MeasurementRun] = {}
    for adapter, jobs in _VARIANTS:
        run = _new(base / f"{adapter}-{jobs}", template, language, adapter)
        assert run.chain("--jobs", str(jobs)) == [0] * len(STAGES)
        run.export()
        result[(adapter, jobs)] = run
    return result


@pytest.fixture(params=_VARIANTS, ids=lambda variant: f"{variant[0]}-jobs{variant[1]}")
def finished(
    request: pytest.FixtureRequest, runs: dict[tuple[str, int], MeasurementRun]
) -> MeasurementRun:
    return runs[request.param]


def _pr_edges(run: MeasurementRun) -> dict[int, PullRequestEdgeRecord]:
    return {row.pr_id: row for row in run.records(PR_EDGES_SCHEMA)}


# --- os valores calculados à mão ----------------------------------------------------------------


def test_every_pull_request_response_matches_the_hand_computed_values(
    finished: MeasurementRun, language: Language
) -> None:
    rows = _pr_edges(finished)
    expected = _PRS[language]

    assert sorted(rows) == list(range(1, 22))
    for number, want in expected.items():
        row = rows[number]
        status = PrEdgeStatus.OK if want.files else PrEdgeStatus.NO_PRODUCTION_FILES
        assert row.status is status, number
        assert row.counts == (want.total, want.between, want.within, want.delta), number
        assert row.production_files == want.files, number
        assert row.touched_modules == want.modules, number
        assert row.creates_or_removes_module is want.creates, number
        assert row.large is want.large, number
        assert row.unresolved == want.unresolved, number
        assert row.reason is None, number


def test_the_per_file_responses_divide_by_the_production_files(
    finished: MeasurementRun, language: Language
) -> None:
    rows = _pr_edges(finished)

    for number, want in _PRS[language].items():
        if not want.files:
            assert rows[number].per_file == (None, None, None, None)
            continue
        expected = tuple(
            round(value / want.files, 4)
            for value in (want.total, want.between, want.within, want.delta)
        )
        assert rows[number].per_file == expected, number
    assert rows[21].per_file == (0.02, 0.01, 0.01, 0.01)
    assert rows[6].per_file == (2.0, 1.0, 1.0, 1.0)


def test_the_total_is_between_plus_within_and_each_edge_counts_once(
    finished: MeasurementRun,
) -> None:
    for row in _pr_edges(finished).values():
        assert row.churn_total == (row.churn_between or 0) + (row.churn_within or 0)
        assert abs(row.boundary_delta or 0) <= (row.churn_between or 0)


def test_the_pull_request_table_carries_the_window_and_the_module_mark(
    finished: MeasurementRun, language: Language
) -> None:
    rows = {pr.pr_id: pr for pr in finished.records(PULL_REQUESTS_SCHEMA)}

    assert sorted(rows) == list(range(1, 22))
    for number, want in _PRS[language].items():
        assert rows[number].fixed_window == _WINDOW_OF_PR[number], number
        assert rows[number].creates_or_removes_module is want.creates, number
        assert rows[number].large is want.large, number
    # a janela por release continua como era (releases após os PRs 4, 7, 12, 17 e 21)
    assert {n: rows[n].window.number for n in rows if rows[n].window} == _RELEASE_WINDOW_OF_PR


def test_the_snapshot_graph_of_each_window_is_the_hand_computed_one(
    finished: MeasurementRun, language: Language
) -> None:
    stored: dict[int, set[tuple[str, str, str]]] = {}
    for edge in finished.records(SNAPSHOT_EDGES_SCHEMA):
        found = (edge.source_file, edge.target_file, edge.kind.value)
        stored.setdefault(edge.window, set()).add(found)

    assert stored == _EDGES[language]


def test_the_edges_carry_the_module_of_both_ends(
    finished: MeasurementRun, language: Language
) -> None:
    known = set(_BOUNDARY[language])
    for edge in finished.records(SNAPSHOT_EDGES_SCHEMA):
        assert edge.source_module in known
        assert edge.target_module in known
        assert (edge.source_module == edge.target_module) is (edge.kind.value == "intra")


def test_the_unresolved_imports_are_logged_with_their_example(
    finished: MeasurementRun, language: Language
) -> None:
    logged = {
        (row.window, row.kind.value): (row.count, row.examples)
        for row in finished.records(UNRESOLVED_IMPORTS_SCHEMA)
        if row.count
    }

    assert logged == _UNRESOLVED[language]


def test_b_and_the_growth_of_every_module_and_window_are_the_hand_computed_ones(
    finished: MeasurementRun, language: Language
) -> None:
    rows = {(row.module, row.window): row for row in finished.records(MODULE_WINDOWS_SCHEMA)}
    modules = _BOUNDARY[language]

    assert set(rows) == {(module, window) for module in modules for window in (1, 2, 3, 4)}
    for module, want in modules.items():
        assert [rows[(module, w)].boundary for w in (1, 2, 3, 4)] == list(want.b), module
        assert [rows[(module, w)].prs_touching for w in (1, 2, 3, 4)] == list(want.touching)
        first = rows[(module, 1)]
        assert (first.previous_window, first.relative_growth, first.absolute_growth) == (
            None,
            None,
            None,
        )
        for window, relative in zip((2, 3, 4), want.relative, strict=True):
            row = rows[(module, window)]
            assert row.previous_window == window - 1
            assert row.absolute_growth == want.b[window - 1] - want.b[window - 2]
            assert row.growth_per_30_days == float(row.absolute_growth)
            assert row.relative_growth == relative, (module, window)
    for (_, window), row in rows.items():
        assert (row.prs_in_window, row.prs_ok_in_window) == _PRS_IN_WINDOW[window]


def test_validate_passes_with_all_the_validation_rules(finished: MeasurementRun) -> None:
    study = load_config(finished.config_file).study
    loaded = CsvContractLoader(finished.backend).load(finished.member, frozenset())
    rules = default_validation_rules(
        study.configured_grid(), study.unresolved_ratio_max, study.diff_local_min_agreement
    )

    assert len(rules) == _RULE_COUNT
    assert loaded.violations == ()
    assert run_rules(loaded.dataset, rules).violations == ()
    assert finished.validation_report().strip() == "OK"


def test_the_diff_local_gate_measured_every_production_pull_request(
    finished: MeasurementRun,
) -> None:
    rows = finished.records(DIFF_LOCAL_SCHEMA)

    assert sorted(row.pr_id for row in rows) == [n for n in range(1, 22) if n != 7]


# --- determinismo -------------------------------------------------------------------------------


def _without_time(name: str, data: bytes) -> bytes:
    """O CSV sem as colunas que dependem do relógio (``tempo_ms`` de ``pr_arestas``)."""
    table = name.rsplit("_", 1)[0]
    drop = _TIME_COLUMNS.get(table, ())
    if not drop:
        return data
    rows = list(csv.reader(io.StringIO(data.decode("utf-8"), newline="")))
    keep = [index for index, column in enumerate(rows[0]) if column not in drop]
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerows([[row[index] for index in keep] for row in rows])
    return out.getvalue().encode("utf-8")


def _exports(run: MeasurementRun) -> dict[str, bytes]:
    return {name: _without_time(name, data) for name, data in run.exported().items()}


def _side_files(run: MeasurementRun) -> dict[str, bytes]:
    """Os arquivos que as etapas gravam fora do armazenamento e que não dependem do relógio."""
    root = run.data_dir
    member = run.member.value
    wanted = [*(root / "modulos").rglob("*.json")]
    wanted += [root / "logs" / f"validacao_{member}.txt"]
    wanted += [path for stem in _SUMMARIES for path in root.rglob(f"{stem}_{member}.csv")]
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(wanted)}


def test_the_exported_csvs_are_equal_byte_for_byte_in_the_four_runs(
    runs: dict[tuple[str, int], MeasurementRun],
) -> None:
    reference = runs[("csv", 1)]
    expected = _exports(reference)

    assert "pr_arestas_" + reference.member.value + ".csv" in expected
    for key, run in runs.items():
        assert _exports(run) == expected, key


def test_the_raw_export_differs_at_most_in_the_time_column(
    runs: dict[tuple[str, int], MeasurementRun],
) -> None:
    reference = runs[("csv", 1)].exported()

    for key, run in runs.items():
        for name, data in run.exported().items():
            if data != reference[name]:
                assert name.startswith("pr_arestas_"), (key, name)


def test_the_module_files_and_the_validation_outputs_are_equal_in_the_four_runs(
    runs: dict[tuple[str, int], MeasurementRun],
) -> None:
    expected = _side_files(runs[("csv", 1)])

    assert any(name.endswith("modules.json") for name in expected)
    assert any("diff_local_resumo" in name for name in expected)
    assert any("extratibilidade" in name for name in expected)
    for key, run in runs.items():
        assert _side_files(run) == expected, key


def test_the_quality_control_and_the_metadata_are_equal_in_the_four_runs(
    runs: dict[tuple[str, int], MeasurementRun],
) -> None:
    expected = runs[("csv", 1)].deterministic_logs()

    for key, run in runs.items():
        assert run.deterministic_logs() == expected, key


# --- retomada, --force e --only -----------------------------------------------------------------


def _prepare(run: MeasurementRun) -> None:
    """Tudo o que vem antes de ``extract-pr-edges``."""
    before = STAGES[: STAGES.index(extract_pr_edges)]
    assert run.run(before) == [0] * len(before)


def _finish(run: MeasurementRun, *options: str) -> None:
    """As etapas que vêm depois de ``extract-pr-edges``, menos a validação final."""
    after = STAGES[STAGES.index(extract_pr_edges) + 1 : -1]
    run.run(after, *options)


def _commits(run: MeasurementRun, number: int) -> frozenset[str]:
    """O pai e o commit de merge do PR ``number`` (o PR ``n`` é o commit ``n``)."""
    shas = run.measurement.template.commits[run.repos[0].repo_id]
    return frozenset({shas[number - 1], shas[number]})


def _all_commits(run: MeasurementRun) -> frozenset[str]:
    return frozenset(run.measurement.template.commits[run.repos[0].repo_id])


def _data(run: MeasurementRun) -> list[tuple[str, ...]]:
    """``pr_arestas`` sem a coluna de tempo e o motivo, ordenado por PR."""
    skipped = {"tempo_ms", "motivo"}
    rows = [PR_EDGES_SCHEMA.encode(r) for r in run.records(PR_EDGES_SCHEMA)]
    return sorted(tuple(v for k, v in row.items() if k not in skipped) for row in rows)


@pytest.fixture(params=("csv", "sqlite"))
def prepared(request: pytest.FixtureRequest, template: Template, tmp_path: Path) -> MeasurementRun:
    run = _new(tmp_path / "run", template, Language.PYTHON, str(request.param))
    _prepare(run)
    return run


@pytest.fixture(scope="module")
def clean_data(
    template: Template, tmp_path_factory: pytest.TempPathFactory
) -> list[tuple[str, ...]]:
    run = _new(tmp_path_factory.mktemp("clean") / "run", template, Language.PYTHON, "csv")
    _prepare(run)
    assert run.command(extract_pr_edges) == 0
    return _data(run)


def test_resuming_after_an_injected_failure_redoes_only_the_failed_pull_request(
    prepared: MeasurementRun, clean_data: list[tuple[str, ...]]
) -> None:
    world = prepared.measurement
    world.failures.poisoned.add(_commits(prepared, 9))

    assert prepared.command(extract_pr_edges) == 1

    rows = _pr_edges(prepared)
    assert sorted(rows) == list(range(1, 22))
    failed = [number for number, row in rows.items() if row.status is PrEdgeStatus.FAILURE]
    assert failed == [9]
    assert rows[9].reason is not None
    assert rows[9].counts == (None, None, None, None)
    marks = {
        pr.pr_id: pr.creates_or_removes_module for pr in prepared.records(PULL_REQUESTS_SCHEMA)
    }
    assert marks[9] is None
    assert marks[12] is True
    _finish(prepared)
    # por desenho, uma falha registrada é uma linha de pr_arestas: a regra de cobertura só pega
    # o PR que nunca foi processado, então a falha aparece no status e no código de saída da etapa
    assert prepared.command(validate) == 0

    world.failures.poisoned.clear()
    world.extractor.requests.clear()
    assert prepared.command(extract_pr_edges) == 0

    assert world.extractor.requests == [_commits(prepared, 9)]  # só o PR 9, e só os seus commits
    assert _data(prepared) == clean_data
    # as etapas seguintes não se invalidam sozinhas: quem depende de pr_arestas é refeito à mão
    _finish(prepared, "--force")
    assert prepared.command(validate) == 0
    assert prepared.validation_report().strip() == "OK"


def test_a_failure_makes_the_batch_fall_back_to_one_request_per_pull_request(
    prepared: MeasurementRun,
) -> None:
    world = prepared.measurement
    world.failures.poisoned.add(_commits(prepared, 9))

    prepared.command(extract_pr_edges)

    requests = world.extractor.requests
    assert requests[0] == _all_commits(prepared)  # o lote com todos os PRs
    assert len(requests) == 1 + 20  # o lote e os 20 PRs com arquivo de produção, um a um
    assert requests.count(_commits(prepared, 9)) == 1


def test_running_again_redoes_nothing_and_force_redoes_everything_with_the_same_data(
    prepared: MeasurementRun, clean_data: list[tuple[str, ...]]
) -> None:
    extractor = prepared.measurement.extractor
    assert prepared.command(extract_pr_edges) == 0
    extractor.requests.clear()
    before = _data(prepared)

    assert prepared.command(extract_pr_edges) == 0
    assert extractor.requests == []

    assert prepared.command(extract_pr_edges, "--force") == 0
    assert extractor.requests == [_all_commits(prepared)]  # um lote com todos os PRs
    assert _data(prepared) == before == clean_data


def test_only_limits_the_stage_to_the_chosen_repository(prepared: MeasurementRun) -> None:
    extractor = prepared.measurement.extractor
    other = RepoId("acme", "elsewhere")

    assert prepared.command(extract_pr_edges, "--only", other.value) == 0
    assert extractor.requests == []
    assert prepared.records(PR_EDGES_SCHEMA) == []

    assert prepared.command(extract_pr_edges, "--only", prepared.repos[0].repo_id.value) == 0
    assert len(prepared.records(PR_EDGES_SCHEMA)) == 21


def test_a_forced_rerun_of_another_repository_leaves_the_stored_rows_alone(
    prepared: MeasurementRun,
) -> None:
    assert prepared.command(extract_pr_edges) == 0
    before = _data(prepared)
    prepared.measurement.extractor.requests.clear()
    other = RepoId("acme", "elsewhere")

    assert prepared.command(extract_pr_edges, "--force", "--only", other.value) == 0

    assert _data(prepared) == before
    assert prepared.measurement.extractor.requests == []
