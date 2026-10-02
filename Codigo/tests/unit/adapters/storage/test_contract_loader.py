from pathlib import Path

from revarq.adapters.storage.contract_loader import CsvContractLoader
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schemas.pull_requests import PULL_REQUESTS_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.domain.models.member import Member
from tests.fakes.contract_builders import pull_request_record, repo, repository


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
