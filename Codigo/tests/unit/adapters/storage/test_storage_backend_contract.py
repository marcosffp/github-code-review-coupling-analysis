"""Contrato das portas ``RecordReader``/``RecordWriter``, rodado em todos os backends."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from revarq.adapters.storage.backend import StorageBackend
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.diff_local import DIFF_LOCAL_SCHEMA
from revarq.adapters.storage.schemas.module_window_sar_metrics import MODULE_WINDOW_SAR_SCHEMA
from revarq.adapters.storage.schemas.module_windows import MODULE_WINDOWS_SCHEMA
from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from revarq.adapters.storage.schemas.pr_edges import PR_EDGES_SCHEMA
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_sar_metrics import PULL_REQUEST_SAR_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.schemas.snapshot_edges import (
    SNAPSHOT_EDGES_SCHEMA,
    SNAPSHOT_MODULES_SCHEMA,
    UNRESOLVED_IMPORTS_SCHEMA,
)
from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.adapters.storage.sqlite.sqlite_storage_backend import SqliteStorageBackend
from revarq.domain.errors import ContractViolation
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.snapshot_edge_record import SnapshotEdgeKind
from tests.fakes.contract_builders import pull_request_record, release, sha, snapshot_row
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
from tests.fakes.pr_edge_builders import (
    failed_pr_edge_row,
    pr_edge_row,
    pr_edge_rows_without_production,
)
from tests.fakes.sar_builders import module_window_sar_row, sar_row
from tests.fakes.snapshot_edge_builders import edge_row, full_log, log_row, module_count_row

type _Factory = Callable[[Path], StorageBackend]

_FACTORIES: dict[str, _Factory] = {"csv": CsvStorageBackend, "sqlite": SqliteStorageBackend}
_MEGABYTE = 1024 * 1024
_NOW = datetime(2026, 2, 1, tzinfo=UTC)


@pytest.fixture(params=sorted(_FACTORIES))
def factory(request: pytest.FixtureRequest) -> _Factory:
    return _FACTORIES[request.param]


@pytest.fixture
def backend(factory: _Factory, tmp_path: Path) -> StorageBackend:
    return factory(tmp_path)


def _unit(repo: str) -> Callable[[ReleaseRecord], bool]:
    return lambda record: record.repo_id == RepoId.from_full_name(repo)


def test_reading_before_any_write_gives_nothing(backend: StorageBackend) -> None:
    assert backend.reader(RELEASES_SCHEMA, "P1").read_all() == []


def test_overwrite_then_read_is_ordered_by_the_textual_key(backend: StorageBackend) -> None:
    records = [release(1, "b/b"), release(0, "b/b"), release(1, "a/a"), release(0, "a/a")]

    backend.writer(RELEASES_SCHEMA, "P1").overwrite(records)

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [(r.repo_id.value, r.release_index.position) for r in read] == [
        ("a__a", 0),
        ("a__a", 1),
        ("b__b", 0),
        ("b__b", 1),
    ]


def test_integer_keys_are_ordered_as_text_like_the_csv_files(backend: StorageBackend) -> None:
    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite(
        [pull_request_record(9), pull_request_record(10), pull_request_record(2)]
    )

    read = backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()

    assert [r.pr_id for r in read] == [10, 2, 9]


def test_replace_matching_swaps_only_the_selected_records(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "a/a"), release(0, "b/b")])

    writer.replace_matching(_unit("a/a"), [release(0, "a/a", commit_char="c")])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert {(r.repo_id.value, r.commit_sha.value[0]) for r in read} == {
        ("a__a", "c"),
        ("b__b", "a"),
    }


def test_replacing_the_same_unit_twice_is_idempotent(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    reader = backend.reader(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "b/b")])

    writer.replace_matching(_unit("a/a"), [release(0, "a/a"), release(1, "a/a")])
    first = reader.read_all()
    writer.replace_matching(_unit("a/a"), [release(0, "a/a"), release(1, "a/a")])

    assert reader.read_all() == first


def test_replace_matching_with_no_new_records_removes_the_unit(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "a/a"), release(0, "b/b")])

    writer.replace_matching(_unit("a/a"), [])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [r.repo_id.value for r in read] == ["b__b"]


def test_replace_matching_accepts_any_predicate(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(position, "a/a") for position in range(4)])

    writer.replace_matching(lambda record: record.release_index.position % 2 == 1, [])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [r.release_index.position for r in read] == [0, 2]


def test_duplicated_keys_are_refused_and_the_previous_content_stays(
    backend: StorageBackend,
) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    writer.overwrite([release(0, "a/a"), release(0, "b/b")])

    with pytest.raises(ContractViolation, match="duplicated"):
        writer.replace_matching(_unit("a/a"), [release(1, "a/a"), release(1, "a/a")])
    with pytest.raises(ContractViolation, match="duplicated"):
        writer.overwrite([release(0, "c/c"), release(0, "c/c")])

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [r.repo_id.value for r in read] == ["a__a", "b__b"]


def test_a_new_backend_on_the_same_directory_sees_the_data(
    factory: _Factory, tmp_path: Path
) -> None:
    factory(tmp_path).writer(RELEASES_SCHEMA, "P1").overwrite([release(0, "a/a")])

    read = factory(tmp_path).reader(RELEASES_SCHEMA, "P1").read_all()

    assert read == [release(0, "a/a")]


def test_suffixes_keep_files_apart(backend: StorageBackend) -> None:
    backend.writer(RELEASES_SCHEMA, "P1").overwrite([release(0, "a/a")])
    backend.writer(RELEASES_SCHEMA, "P2").overwrite([release(0, "b/b")])

    assert backend.reader(RELEASES_SCHEMA, "P1").read_all() == [release(0, "a/a")]
    assert backend.reader(RELEASES_SCHEMA, "P2").read_all() == [release(0, "b/b")]


def test_every_field_type_round_trips(backend: StorageBackend) -> None:
    record = replace(
        pull_request_record(7),
        touched_modules=("core", "ui/\u03b1"),
        touched_module_count=2,
        merge_time_hours=12.5,
        in_delta_sample=True,
    )
    other = replace(
        pull_request_record(8), touched_modules=(), touched_module_count=0, in_delta_sample=False
    )

    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([record, other])

    read = backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()
    assert {r.pr_id: r for r in read} == {7: record, 8: other}


def test_decimals_come_back_rounded_to_the_contract_precision(backend: StorageBackend) -> None:
    record = replace(pull_request_record(1), merge_time_hours=1.23456)

    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()[0].merge_time_hours == 1.23


def test_large_text_and_unicode_survive_untouched(backend: StorageBackend) -> None:
    text = ('ação — 日本語 \U0001f600, "aspas", vírgula,\nlinha nova\r\n' * 30_000)[:_MEGABYTE]
    record = ProgressRecord("collect-prs", "repo", ProgressStatus.FAILURE, _NOW, text)

    backend.writer(PROGRESS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PROGRESS_SCHEMA, "P1").read_all() == [record]


def test_an_optional_value_can_be_missing(backend: StorageBackend) -> None:
    record = ProgressRecord("collect-prs", "repo", ProgressStatus.OK, _NOW, None)

    backend.writer(PROGRESS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PROGRESS_SCHEMA, "P1").read_all() == [record]


_HARD_TEXT = 'ação — 日本語 \U0001f600, "aspas", vírgula;\n\tlinha nova\r\n\r fim,'


@pytest.mark.parametrize(
    ("schema", "build"),
    [
        (REVIEWS_SCHEMA, review_row),
        (INLINE_COMMENTS_SCHEMA, inline_row),
        (CONVERSATION_COMMENTS_SCHEMA, conversation_row),
    ],
)
def test_comment_tables_round_trip_difficult_text_and_a_megabyte(
    backend: StorageBackend, schema: Schema[Any], build: Callable[..., Any]
) -> None:
    huge = (_HARD_TEXT * 40_000)[:_MEGABYTE]
    records = [
        build(1, "a", body=_HARD_TEXT),
        build(1, "b", body=huge),
        build(1, "c", body=""),
        build(2, "a", body="  espaço  "),
    ]

    backend.writer(schema, "P1").overwrite(records)

    read = backend.reader(schema, "P1").read_all()
    assert sorted(read, key=repr) == sorted(records, key=repr)


@pytest.mark.parametrize(
    ("schema", "records"),
    [
        (PULL_REQUEST_FILES_SCHEMA, [file_row(1, "a.py"), file_row(1, f"{_HARD_TEXT}.py")]),
        (
            PULL_REQUEST_COMMITS_SCHEMA,
            [commit_row(1, "a"), commit_row(1, "b", 2, author_login=None)],
        ),
    ],
)
def test_file_and_commit_tables_round_trip(
    backend: StorageBackend, schema: Schema[Any], records: list[Any]
) -> None:
    backend.writer(schema, "P1").overwrite(records)

    assert sorted(backend.reader(schema, "P1").read_all(), key=repr) == sorted(records, key=repr)


def test_the_pull_request_table_round_trips_text_details(backend: StorageBackend) -> None:
    record = replace(
        pull_request_record(5),
        title=f"{_HARD_TEXT}\n{'x' * 5000}",
        labels=("bug", "a;b", 'say "hi"'),
        merge_parents=(sha("1"), sha("2")),
        creates_or_removes_module=True,
    )

    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([record])

    assert backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all() == [record]


def test_replace_matching_many_replaces_several_units_at_once(backend: StorageBackend) -> None:
    writer = backend.writer(RELEASES_SCHEMA, "P1")
    many = writer.replace_matching_many  # type: ignore[attr-defined]
    writer.overwrite([release(0, "a/a"), release(0, "b/b"), release(0, "c/c")])

    many(
        lambda record: record.repo_id.value in {"a__a", "b__b"},
        [release(1, "a/a"), release(1, "b/b")],
    )

    read = backend.reader(RELEASES_SCHEMA, "P1").read_all()
    assert [(r.repo_id.value, r.release_index.position) for r in read] == [
        ("a__a", 1),
        ("b__b", 1),
        ("c__c", 0),
    ]


def test_snapshots_round_trip_with_and_without_a_commit(backend: StorageBackend) -> None:
    records = [snapshot_row(1, "a/a", None), snapshot_row(2, "a/a", "b"), snapshot_row(1, "b/b")]

    backend.writer(SNAPSHOTS_SCHEMA, "P1").overwrite(records)

    read = backend.reader(SNAPSHOTS_SCHEMA, "P1").read_all()
    assert sorted(read, key=repr) == sorted(records, key=repr)


def test_a_snapshot_unit_is_replaced_by_repository_and_window(backend: StorageBackend) -> None:
    writer = backend.writer(SNAPSHOTS_SCHEMA, "P1")
    writer.overwrite([snapshot_row(1, "a/a", "a"), snapshot_row(2, "a/a", "a")])

    writer.replace_matching(
        lambda r: r.repo_id == RepoId.from_full_name("a/a") and r.window == 2,
        [snapshot_row(2, "a/a", "f")],
    )

    read = backend.reader(SNAPSHOTS_SCHEMA, "P1").read_all()
    assert [(r.window, r.sha) for r in read] == [(1, sha("a")), (2, sha("f"))]


def test_two_snapshots_with_the_same_key_are_refused(backend: StorageBackend) -> None:
    with pytest.raises(ContractViolation, match="duplicated"):
        backend.writer(SNAPSHOTS_SCHEMA, "P1").overwrite(
            [snapshot_row(1, "a/a", "a"), snapshot_row(1, "a/a", "b")]
        )


def test_the_fixed_window_and_an_empty_release_window_round_trip(backend: StorageBackend) -> None:
    both = replace(pull_request_record(1), fixed_window=24)
    only_grid = replace(pull_request_record(2), window=None, fixed_window=1)
    only_releases = pull_request_record(3)

    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([both, only_grid, only_releases])

    read = backend.reader(PULL_REQUESTS_SCHEMA, "P1").read_all()
    assert {r.pr_id: (r.window, r.fixed_window) for r in read} == {
        1: (both.window, 24),
        2: (None, 1),
        3: (only_releases.window, None),
    }


@pytest.mark.parametrize(
    ("schema", "records"),
    [
        (
            MODULES_SCHEMA,
            [module_row("core"), module_row("pkg.\u00e7\u00e3o", root="src/pkg/\u00e7\u00e3o")],
        ),
        (MODULE_SUMMARIES_SCHEMA, [module_summary("o/r"), module_summary("a/b")]),
        (
            MODULE_SUMMARIES_SCHEMA,
            [module_summary("o/r", production_files=0, module_count=0, largest_share=None)],
        ),
    ],
)
def test_the_module_tables_round_trip(
    backend: StorageBackend, schema: Schema[Any], records: list[Any]
) -> None:
    backend.writer(schema, "P1").overwrite(records)

    assert sorted(backend.reader(schema, "P1").read_all(), key=repr) == sorted(records, key=repr)


def test_a_repository_layout_is_replaced_as_a_unit(backend: StorageBackend) -> None:
    writer = backend.writer(MODULES_SCHEMA, "P1")
    writer.overwrite(
        [
            module_row("core", "a/a"),
            module_row("x", "a/a", root="x"),
            module_row("y", "b/b", root="y"),
        ]
    )

    writer.replace_matching(
        lambda record: record.repo_id == RepoId.from_full_name("a/a"),
        [module_row("z", "a/a", root="z")],
    )

    read = backend.reader(MODULES_SCHEMA, "P1").read_all()
    assert sorted((r.repo_id.value, r.module) for r in read) == [("a__a", "z"), ("b__b", "y")]


@pytest.mark.parametrize(
    ("schema", "records"),
    [
        (
            SNAPSHOT_EDGES_SCHEMA,
            [
                edge_row("src/pkg/\u00e7.py", "src/pkg/api/b.py"),
                edge_row("src/pkg/a.py", "src/pkg/api/b.py", window=2),
                edge_row(
                    "src/pkg/a.py",
                    "src/pkg/x.py",
                    source_module=None,
                    kind=SnapshotEdgeKind.IGNORED,
                ),
            ],
        ),
        (UNRESOLVED_IMPORTS_SCHEMA, [*full_log(workspace=2, alias=1), *full_log("a/b", 3)]),
        (UNRESOLVED_IMPORTS_SCHEMA, [log_row(count=2, examples=("a;b", 'q"uote'))]),
        (SNAPSHOT_MODULES_SCHEMA, [module_count_row("core"), module_count_row("pkg.api", 0)]),
    ],
)
def test_the_snapshot_graph_tables_round_trip(
    backend: StorageBackend, schema: Schema[Any], records: list[Any]
) -> None:
    backend.writer(schema, "P1").overwrite(records)

    assert sorted(backend.reader(schema, "P1").read_all(), key=repr) == sorted(records, key=repr)


def test_the_pr_edge_rows_of_every_status_round_trip(backend: StorageBackend) -> None:
    records = [
        pr_edge_row(1, boundary_delta=-1, boundary_delta_per_file=-0.5, touched_modules=("a", "b")),
        failed_pr_edge_row(2),
        pr_edge_rows_without_production(3),
    ]
    backend.writer(PR_EDGES_SCHEMA, "P1").overwrite(records)

    assert backend.reader(PR_EDGES_SCHEMA, "P1").read_all() == records


def test_a_batch_of_pr_edge_rows_replaces_only_its_pull_requests(backend: StorageBackend) -> None:
    writer = backend.writer(PR_EDGES_SCHEMA, "P1")
    writer.overwrite([pr_edge_row(1), pr_edge_row(2), pr_edge_row(3, "a/b")])

    writer.replace_matching(
        lambda row: row.repo_id.value == "o__r" and row.pr_id in {1, 2},
        [failed_pr_edge_row(1), pr_edge_row(2, churn_total=3)],
    )

    read = backend.reader(PR_EDGES_SCHEMA, "P1").read_all()
    assert sorted((r.repo_id.value, r.pr_id, r.status.value) for r in read) == [
        ("a__b", 3, "ok"),
        ("o__r", 1, "falha"),
        ("o__r", 2, "ok"),
    ]


def test_the_module_window_rows_round_trip_with_their_empty_cells(backend: StorageBackend) -> None:
    first = module_window_row(
        "a",
        1,
        previous_window=None,
        previous_boundary=None,
        relative_growth=None,
        absolute_growth=None,
        growth_per_30_days=None,
    )
    from_zero = module_window_row(
        "a", 2, previous_boundary=0, absolute_growth=3, relative_growth=None
    )
    records = [
        first,
        from_zero,
        module_window_row(
            "b", 2, boundary=1, absolute_growth=-1, relative_growth=-0.5, growth_per_30_days=-0.5
        ),
    ]
    backend.writer(MODULE_WINDOWS_SCHEMA, "P1").overwrite(records)

    assert sorted(backend.reader(MODULE_WINDOWS_SCHEMA, "P1").read_all(), key=repr) == sorted(
        records, key=repr
    )


def test_replacing_the_module_windows_of_one_repository_keeps_the_others(
    backend: StorageBackend,
) -> None:
    writer = backend.writer(MODULE_WINDOWS_SCHEMA, "P1")
    writer.overwrite([module_window_row("a", 2), module_window_row("a", 2, "x/y")])

    writer.replace_matching(
        lambda row: row.repo_id.value == "o__r",
        [
            module_window_row(
                "b", 2, boundary=4, absolute_growth=2, relative_growth=1.0, growth_per_30_days=2.0
            )
        ],
    )

    read = backend.reader(MODULE_WINDOWS_SCHEMA, "P1").read_all()
    assert sorted((r.repo_id.value, r.module) for r in read) == [("o__r", "b"), ("x__y", "a")]


def test_the_diff_local_rows_of_both_statuses_round_trip(backend: StorageBackend) -> None:
    records = [
        diff_local_row(1),
        diff_local_row(2, local_edges=3, full_edges=3, only_local=1, only_full=1, agreement=0.5),
        failed_diff_local_row(3),
    ]
    backend.writer(DIFF_LOCAL_SCHEMA, "P1").overwrite(records)

    assert backend.reader(DIFF_LOCAL_SCHEMA, "P1").read_all() == records


def test_a_repository_of_diff_local_rows_is_replaced_as_a_whole(backend: StorageBackend) -> None:
    writer = backend.writer(DIFF_LOCAL_SCHEMA, "P1")
    writer.overwrite([diff_local_row(1), diff_local_row(2), diff_local_row(1, "a/b")])

    writer.replace_matching(lambda row: row.repo_id.value == "o__r", [failed_diff_local_row(5)])

    read = backend.reader(DIFF_LOCAL_SCHEMA, "P1").read_all()
    assert sorted((r.repo_id.value, r.pr_id) for r in read) == [("a__b", 1), ("o__r", 5)]


def test_the_sar_rows_round_trip_with_their_empty_cells(backend: StorageBackend) -> None:
    records = [
        sar_row(1),
        sar_row(2, hours_to_first_review=None, author_comment_share=None),
        sar_row(3, creates_or_removes_module=None, review_activity_score=0.123457),
    ]
    backend.writer(PULL_REQUEST_SAR_SCHEMA, "consolidado").overwrite(records)

    read = backend.reader(PULL_REQUEST_SAR_SCHEMA, "consolidado").read_all()

    assert sorted(read, key=repr) == sorted(records, key=repr)


def test_the_module_window_sar_rows_round_trip_with_their_empty_cells(
    backend: StorageBackend,
) -> None:
    records = [
        module_window_sar_row("a", 2),
        module_window_sar_row("b", 2, prs_count=0, mean_sar=None, shrunk_sar=None),
        module_window_sar_row(
            "a",
            1,
            previous_boundary=None,
            relative_growth=None,
            absolute_growth=None,
            growth_per_30_days=None,
        ),
    ]
    backend.writer(MODULE_WINDOW_SAR_SCHEMA, "consolidado").overwrite(records)

    read = backend.reader(MODULE_WINDOW_SAR_SCHEMA, "consolidado").read_all()

    assert sorted(read, key=repr) == sorted(records, key=repr)
