"""``revarq-export-csv`` de ponta a ponta, com o ``Container`` real, sem rede.

Grava à mão registros em cada adaptador de storage, roda o comando e confere os arquivos de
``exportacao/``: ida e volta, textos difíceis, ordem, repetição, ``--only``, códigos de saída e
que os dois adaptadores geram exatamente os mesmos bytes.
"""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_record_reader import CsvRecordReader
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.coupling import COUPLING_SCHEMA
from revarq.adapters.storage.schemas.deltas import DELTAS_SCHEMA
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.adapters.storage.schemas.edges import EDGES_SCHEMA
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_metrics import PULL_REQUEST_METRICS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.release_metrics import RELEASE_METRICS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.study_metrics import (
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    RELIABILITY_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
)
from revarq.cli.export_csv import main as export_csv
from revarq.config.app_config import AppConfig
from revarq.domain.models.member import Member
from revarq.factories.container import CONSOLIDATED_SUFFIX, FINAL_SUFFIX
from revarq.factories.export_files import EXPORTED_SCHEMAS
from revarq.factories.storage_factory import StorageFactory
from tests.fakes.analysis_builders import pr_metrics, release_metrics_record
from tests.fakes.app_config_builders import build_app_config
from tests.fakes.contract_builders import (
    coupling,
    delta,
    edge,
    pull_request_record,
    release,
    repository,
)
from tests.fakes.detail_builders import (
    commit_row,
    conversation_row,
    file_row,
    inline_row,
    review_row,
)
from tests.fakes.diff_local_builders import diff_local_row, failed_diff_local_row
from tests.fakes.module_builders import module_row, module_summary
from tests.fakes.module_window_builders import module_window_row
from tests.fakes.pr_edge_builders import failed_pr_edge_row, pr_edge_row

_MEMBER = Member.P5
_SUFFIXES = (_MEMBER.value, CONSOLIDATED_SUFFIX)
_HARD = 'why, "exactly"?\r\nsee line 2\n\U0001f600 ção'
_MEGABYTE = ('0123456789abcdef, "q"\r\n' * 60_000)[: 1024 * 1024]
_ADAPTERS = ("csv", "sqlite")


def _records(schema: Schema[Any]) -> list[Any]:
    """Alguns registros de cada schema, fora de ordem e com texto difícil."""
    builders: dict[str, list[Any]] = {
        REPOS_SCHEMA.name: [repository("o/b"), repository("o/a")],
        RELEASES_SCHEMA.name: [release(1), release(0), release(0, "a/a")],
        PULL_REQUESTS_SCHEMA.name: [pull_request_record(10), pull_request_record(2)],
        PULL_REQUEST_FILES_SCHEMA.name: [file_row(2, "b.py"), file_row(2, "a.py")],
        REVIEWS_SCHEMA.name: [review_row(2, "r2", body=_HARD), review_row(2, "r1", body="")],
        INLINE_COMMENTS_SCHEMA.name: [inline_row(2, "c2", body=_MEGABYTE), inline_row(2, "c1")],
        CONVERSATION_COMMENTS_SCHEMA.name: [
            conversation_row(2, "i2", body=_HARD),
            conversation_row(2, "i1", body="a\rb"),
        ],
        PULL_REQUEST_COMMITS_SCHEMA.name: [commit_row(2, "d", 2), commit_row(2, "c", 1)],
        EDGES_SCHEMA.name: [edge(source_file="z.py"), edge(source_file="a.py")],
        COUPLING_SCHEMA.name: [coupling(1), coupling(0)],
        DELTAS_SCHEMA.name: [delta(3), delta(1)],
        MODULES_SCHEMA.name: [module_row("pkg.ç", root="src/pkg/ç"), module_row("core")],
        MODULE_SUMMARIES_SCHEMA.name: [module_summary("o/b"), module_summary("o/a")],
        PR_EDGES_SCHEMA.name: [pr_edge_row(2), failed_pr_edge_row(1)],
        MODULE_WINDOWS_SCHEMA.name: [module_window_row("b", 3), module_window_row("a", 3)],
        DIFF_LOCAL_SCHEMA.name: [diff_local_row(2), failed_diff_local_row(1)],
        PULL_REQUEST_METRICS_SCHEMA.name: [pr_metrics(2), pr_metrics(1)],
        RELEASE_METRICS_SCHEMA.name: [release_metrics_record(1), release_metrics_record(0)],
    }
    return builders.get(schema.name, [])


_METRICS = (
    PULL_REQUEST_METRICS_SCHEMA,
    RELEASE_METRICS_SCHEMA,
    PULL_REQUEST_SAR_SCHEMA,
    MODULE_WINDOW_SAR_SCHEMA,
    MODULE_PAIR_SCHEMA,
    MODULE_TOTAL_SCHEMA,
    REPOSITORY_REVIEW_SCHEMA,
    STUDY_PULL_REQUEST_SCHEMA,
    REPOSITORY_WINDOW_SCHEMA,
    RELIABILITY_SCHEMA,
)
_MEMBER_SCHEMAS = tuple(schema for schema in EXPORTED_SCHEMAS if schema not in _METRICS)


def _suffixes_of(schema: Schema[Any]) -> tuple[str, ...]:
    """As métricas só existem no consolidado; o resto, no integrante e no consolidado."""
    return (CONSOLIDATED_SUFFIX,) if schema in _METRICS else _SUFFIXES


def _populate(backend: StorageBackend) -> None:
    for schema in EXPORTED_SCHEMAS:
        records = _records(schema)
        if not records:
            continue
        for suffix in _suffixes_of(schema):
            backend.writer(schema, suffix).overwrite([_for(suffix, record) for record in records])
    backend.writer(REPOS_SCHEMA, FINAL_SUFFIX).overwrite(_records(REPOS_SCHEMA))


def _for(suffix: str, record: Any) -> Any:
    return replace(record, member=_MEMBER) if hasattr(record, "member") else record


class _Setup:
    def __init__(self, directory: Path, adapter: str) -> None:
        directory.mkdir()
        self.config: AppConfig = build_app_config(directory, _MEMBER, adapter)
        self.config_file = directory / "revarq.toml"
        self.backend = StorageFactory().create(adapter, self.config.run.data_dir)
        self.export_dir = self.config.run.data_dir / "exportacao"

    def run(self, *options: str) -> int:
        return export_csv(["--config", str(self.config_file), *options])

    def exported(self) -> dict[str, bytes]:
        if not self.export_dir.exists():
            return {}
        return {path.name: path.read_bytes() for path in sorted(self.export_dir.iterdir())}


@pytest.fixture(params=_ADAPTERS)
def populated(request: pytest.FixtureRequest, tmp_path: Path) -> _Setup:
    setup = _Setup(tmp_path / request.param, request.param)
    _populate(setup.backend)
    return setup


def test_the_exported_files_read_back_as_the_stored_rows(populated: _Setup) -> None:
    assert populated.run() == 0

    checked = 0
    for schema in EXPORTED_SCHEMAS:
        for suffix in (_MEMBER.value, CONSOLIDATED_SUFFIX, FINAL_SUFFIX):
            path = populated.export_dir / f"{schema.name}_{suffix}.csv"
            stored = populated.backend.reader(schema, suffix).read_all()
            if path.exists():
                assert CsvRecordReader(path, schema).read_all() == stored
                checked += 1
            else:
                assert stored == []
    assert checked >= len(_SUFFIXES) * 10


def test_the_configured_member_has_every_schema_even_when_empty(populated: _Setup) -> None:
    populated.run()

    names = populated.exported()
    for schema in _MEMBER_SCHEMAS:
        assert f"{schema.name}_{_MEMBER.value}.csv" in names
    assert "selecao_candidatos_P5.csv" in names
    assert names["selecao_candidatos_P5.csv"].decode("utf-8").count("\n") == 1  # só o cabeçalho
    assert not any(name.endswith(("_P1.csv", "_P2.csv")) for name in names)


def test_the_hard_text_survives_the_export(populated: _Setup) -> None:
    populated.run()

    raw = populated.exported()["comentarios_conversa_P5.csv"].decode("utf-8")
    assert raw.splitlines()[0].startswith("repo_id,")
    comments = CsvRecordReader(
        populated.export_dir / "comentarios_conversa_P5.csv", CONVERSATION_COMMENTS_SCHEMA
    ).read_all()
    assert [c.body for c in comments] == ["a\rb", _HARD]
    inline = CsvRecordReader(
        populated.export_dir / "comentarios_inline_P5.csv", INLINE_COMMENTS_SCHEMA
    ).read_all()
    assert inline[1].body == _MEGABYTE


def test_running_the_export_twice_gives_identical_bytes(populated: _Setup) -> None:
    populated.run()
    first = populated.exported()

    populated.run()

    assert populated.exported() == first


def test_sqlite_and_csv_give_byte_identical_exports(tmp_path: Path) -> None:
    exports = []
    for adapter in _ADAPTERS:
        setup = _Setup(tmp_path / adapter, adapter)
        _populate(setup.backend)
        assert setup.run() == 0
        exports.append(setup.exported())

    assert exports[0] == exports[1]
    assert exports[0]


def test_the_csv_export_equals_the_stored_canonical_files(tmp_path: Path) -> None:
    setup = _Setup(tmp_path / "csv", "csv")
    _populate(setup.backend)
    setup.run()

    stored = setup.config.run.data_dir / "dados" / "reviews_P5.csv"
    assert setup.exported()["reviews_P5.csv"] == stored.read_bytes()


def test_only_exports_just_that_schema(populated: _Setup) -> None:
    assert populated.run("--only", "reviews") == 0

    assert sorted(populated.exported()) == ["reviews_P5.csv", "reviews_consolidado.csv"]


def test_only_can_repeat(populated: _Setup) -> None:
    assert populated.run("--only", "reviews", "--only", "repos") == 0

    assert sorted(populated.exported()) == [
        "repos_P5.csv",
        "repos_consolidado.csv",
        "repos_final.csv",
        "reviews_P5.csv",
        "reviews_consolidado.csv",
    ]


def test_an_unknown_schema_exits_with_two_and_writes_nothing(
    populated: _Setup, capsys: pytest.CaptureFixture[str]
) -> None:
    assert populated.run("--only", "nope") == 2

    error = capsys.readouterr().err
    assert "configuration error: unknown schema 'nope'" in error
    assert "reviews" in error
    assert populated.exported() == {}


def test_an_empty_storage_exports_only_headers_of_the_configured_member(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    setup = _Setup(tmp_path / "sqlite", "sqlite")

    assert setup.run() == 0

    exported = setup.exported()
    assert sorted(exported) == sorted(f"{s.name}_P5.csv" for s in _MEMBER_SCHEMAS)
    for schema in _MEMBER_SCHEMAS:
        header = ",".join(schema.header) + "\n"
        assert exported[f"{schema.name}_P5.csv"].decode("utf-8") == header
    assert f"export-csv: {len(_MEMBER_SCHEMAS)} completed" in capsys.readouterr().out


def test_a_corrupt_source_file_fails_that_file_only_and_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    setup = _Setup(tmp_path / "csv", "csv")
    _populate(setup.backend)
    bad = setup.config.run.data_dir / "dados" / "releases_P5.csv"
    bad.write_text("wrong,header\n1,2\n", encoding="utf-8")

    assert setup.run() == 1

    out = capsys.readouterr().out
    assert "failed releases_P5: " in out
    assert "unexpected header" in out
    assert "reviews_P5.csv" in setup.exported()
    assert "releases_P5.csv" not in setup.exported()


def test_the_csv_adapter_says_that_the_data_is_already_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    setup = _Setup(tmp_path / "csv", "csv")

    setup.run()

    assert "already CSV" in capsys.readouterr().out


def test_the_sqlite_adapter_prints_no_such_notice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    setup = _Setup(tmp_path / "sqlite", "sqlite")

    setup.run()

    assert "already CSV" not in capsys.readouterr().out
