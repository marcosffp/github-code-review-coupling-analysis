from pathlib import Path
from typing import Any

from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.modules import MODULE_SUMMARIES_SCHEMA, MODULES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_commits import PULL_REQUEST_COMMITS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_conversation_comments import (
    CONVERSATION_COMMENTS_SCHEMA,
)
from revarq.adapters.storage.schemas.pull_request_files import PULL_REQUEST_FILES_SCHEMA
from revarq.adapters.storage.schemas.pull_request_inline_comments import INLINE_COMMENTS_SCHEMA
from revarq.adapters.storage.schemas.pull_request_reviews import REVIEWS_SCHEMA
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.adapters.storage.schemas.snapshots import SNAPSHOTS_SCHEMA
from revarq.adapters.storage.unit_write import UnitWrite
from revarq.domain.models.member import Member
from tests.fakes.contract_builders import pull_request_record, repo, repository, snapshot_row
from tests.fakes.detail_builders import (
    commit_row,
    conversation_row,
    file_row,
    inline_row,
    review_row,
)
from tests.fakes.module_builders import consistent_modules


def _loader(tmp_path: Path) -> tuple[CsvStorageBackend, CsvContractLoader]:
    backend = CsvStorageBackend(tmp_path)
    return backend, CsvContractLoader(backend)


def test_clean_files_load_without_violations(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    backend.writer(REPOS_SCHEMA, "P1").overwrite([repository()])
    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([pull_request_record(1)])

    loaded = loader.load(Member.P1, frozenset({repo("a/b")}))

    assert loaded.violations == ()
    assert loaded.dataset.repositories == (repository(),)
    assert loaded.dataset.pull_requests == (pull_request_record(1),)
    assert loaded.dataset.justified_short_repos == frozenset({repo("a/b")})


def test_missing_files_become_an_empty_dataset(tmp_path: Path) -> None:
    _, loader = _loader(tmp_path)

    loaded = loader.load(Member.P2, frozenset())

    assert loaded.violations == ()
    assert loaded.dataset.repositories == ()
    assert loaded.dataset.pull_requests == ()
    assert loaded.dataset.deltas == ()


def test_duplicate_key_is_reported_not_raised(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    backend.writer(PULL_REQUESTS_SCHEMA, "P1").overwrite([pull_request_record(7)])
    path = backend.path_for(PULL_REQUESTS_SCHEMA, "P1")
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*lines, lines[1]]) + "\n", encoding="utf-8")

    loaded = loader.load(Member.P1, frozenset())

    assert [(v.rule, v.file, v.key) for v in loaded.violations] == [
        ("duplicate_key", "pr_dados.csv", "o__r,7")
    ]
    assert len(loaded.dataset.pull_requests) == 2


def test_missing_column_becomes_a_format_violation(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    path = backend.path_for(REPOS_SCHEMA, "P3")
    path.parent.mkdir(parents=True)
    path.write_text("repo_id,integrante\no__r,P3\n", encoding="utf-8")

    loaded = loader.load(Member.P3, frozenset())

    assert [(v.rule, v.file) for v in loaded.violations] == [("format", "repos.csv")]
    assert "unexpected header" in loaded.violations[0].message
    assert loaded.dataset.repositories == ()


def test_undecodable_file_becomes_a_format_violation(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    path = backend.path_for(REPOS_SCHEMA, "P4")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff\xfe\x00bad")

    loaded = loader.load(Member.P4, frozenset())

    assert [v.rule for v in loaded.violations] == ["format"]


def test_the_detail_tables_are_loaded_into_the_dataset(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    backend.write_unit("P1", _unit(1))

    loaded = loader.load(Member.P1, frozenset())

    assert loaded.violations == ()
    assert loaded.dataset.files == (file_row(1),)
    assert loaded.dataset.reviews == (review_row(1),)
    assert loaded.dataset.inline_comments == (inline_row(1),)
    assert loaded.dataset.conversation_comments == (conversation_row(1),)
    assert loaded.dataset.commits == (commit_row(1),)


def test_the_module_tables_are_loaded_into_the_dataset(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    modules, summaries = consistent_modules()
    backend.writer(MODULES_SCHEMA, "P1").overwrite(modules)
    backend.writer(MODULE_SUMMARIES_SCHEMA, "P1").overwrite(summaries)

    loaded = loader.load(Member.P1, frozenset())

    assert loaded.violations == ()
    assert loaded.dataset.modules == modules
    assert loaded.dataset.module_summaries == summaries


def test_a_duplicate_module_is_reported_under_its_file(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    backend.writer(MODULES_SCHEMA, "P1").overwrite(consistent_modules()[0])
    path = backend.path_for(MODULES_SCHEMA, "P1")
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*lines, lines[1]]) + "\n", encoding="utf-8")

    loaded = loader.load(Member.P1, frozenset())

    assert [(v.rule, v.file, v.key) for v in loaded.violations] == [
        ("duplicate_key", "modulos.csv", "o__r,core")
    ]


def test_a_duplicate_key_in_a_detail_table_is_reported_under_its_file(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    backend.write_unit("P1", _unit(1))
    path = backend.path_for(REVIEWS_SCHEMA, "P1")
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*lines, lines[1]]) + "\n", encoding="utf-8")

    loaded = loader.load(Member.P1, frozenset())

    assert [(v.rule, v.file, v.key) for v in loaded.violations] == [
        ("duplicate_key", "reviews.csv", "o__r,1,rv1")
    ]


def test_an_old_pr_dados_without_the_new_columns_is_a_clear_format_violation(
    tmp_path: Path,
) -> None:
    backend, loader = _loader(tmp_path)
    path = backend.path_for(PULL_REQUESTS_SCHEMA, "P1")
    path.parent.mkdir(parents=True)
    path.write_text("repo_id,pr_id\no__r,1\n", encoding="utf-8")

    loaded = loader.load(Member.P1, frozenset())

    assert [(v.rule, v.file) for v in loaded.violations] == [("format", "pr_dados.csv")]


def _unit(pr_id: int) -> list[UnitWrite[Any]]:
    scope = {"repo_id": repo("o/r"), "pr_id": pr_id}
    return [
        UnitWrite(PULL_REQUEST_FILES_SCHEMA, scope, (file_row(pr_id),)),
        UnitWrite(REVIEWS_SCHEMA, scope, (review_row(pr_id),)),
        UnitWrite(INLINE_COMMENTS_SCHEMA, scope, (inline_row(pr_id),)),
        UnitWrite(CONVERSATION_COMMENTS_SCHEMA, scope, (conversation_row(pr_id),)),
        UnitWrite(PULL_REQUEST_COMMITS_SCHEMA, scope, (commit_row(pr_id),)),
    ]


def test_snapshots_are_loaded_into_the_dataset(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    rows = [snapshot_row(1, char=None), snapshot_row(2)]
    backend.writer(SNAPSHOTS_SCHEMA, "P1").overwrite(rows)

    loaded = loader.load(Member.P1, frozenset())

    assert loaded.violations == ()
    assert loaded.dataset.snapshots == tuple(rows)


def test_a_repeated_snapshot_key_is_reported(tmp_path: Path) -> None:
    backend, loader = _loader(tmp_path)
    path = backend.path_for(SNAPSHOTS_SCHEMA, "P1")
    backend.writer(SNAPSHOTS_SCHEMA, "P1").overwrite([snapshot_row(1)])
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*lines, lines[-1]]) + "\n", encoding="utf-8")

    violations = loader.load(Member.P1, frozenset()).violations

    assert [(v.rule, v.file) for v in violations] == [("duplicate_key", "snapshots.csv")]
