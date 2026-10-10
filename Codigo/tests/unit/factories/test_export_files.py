import importlib
import pkgutil
from pathlib import Path

import revarq.adapters.storage.schemas as schemas_package
from revarq.adapters.storage.csv.csv_storage_backend import CsvStorageBackend
from revarq.adapters.storage.schema import Schema
from revarq.adapters.storage.schemas.candidates_list import CANDIDATE_LIST_SCHEMA
from revarq.adapters.storage.schemas.progress import PROGRESS_SCHEMA
from revarq.adapters.storage.schemas.releases import RELEASES_SCHEMA
from revarq.adapters.storage.schemas.repos import REPOS_SCHEMA
from revarq.domain.models.member import Member
from revarq.factories.export_files import EXPORTED_SCHEMAS, export_files
from revarq.ports.csv_export import ExportFile
from tests.fakes.contract_builders import release, repository


def _declared_schemas() -> set[str]:
    found: set[str] = set()
    for module_info in pkgutil.iter_modules(schemas_package.__path__):
        module = importlib.import_module(f"{schemas_package.__name__}.{module_info.name}")
        found.update(value.name for value in vars(module).values() if isinstance(value, Schema))
    return found


def _files(backend: CsvStorageBackend, tmp_path: Path, member: Member) -> dict[str, ExportFile]:
    files = export_files(
        backend, tmp_path / "out", member, consolidated="consolidado", final="final"
    )
    return {file.name: file for file in files}


def test_every_declared_schema_but_the_checkpoint_is_exported() -> None:
    exported = {schema.name for schema in EXPORTED_SCHEMAS}

    assert exported == _declared_schemas() - {PROGRESS_SCHEMA.name, CANDIDATE_LIST_SCHEMA.name}


def test_there_is_a_file_per_member_plus_the_consolidated_and_the_final(tmp_path: Path) -> None:
    names = _files(CsvStorageBackend(tmp_path / "data"), tmp_path, Member.P3)

    for member in Member:
        assert f"repos_{member.value}" in names
        assert f"selecao_candidatos_{member.value}" in names
    assert "repos_consolidado" in names
    assert "metricas_pr_consolidado" in names
    assert "repos_final" in names
    assert "metricas_pr_final" not in names
    assert not any(name.startswith("progresso") for name in names)


def test_the_order_is_stable_and_the_names_are_unique(tmp_path: Path) -> None:
    backend = CsvStorageBackend(tmp_path / "data")

    first = list(_files(backend, tmp_path, Member.P3))
    second = list(_files(backend, tmp_path, Member.P3))

    assert first == second
    assert len(first) == len(set(first))


def test_a_file_carries_the_name_of_its_schema(tmp_path: Path) -> None:
    files = _files(CsvStorageBackend(tmp_path / "data"), tmp_path, Member.P1)

    assert files["releases_P2"].schema == RELEASES_SCHEMA.name
    assert files["repos_final"].schema == REPOS_SCHEMA.name


def test_the_configured_member_always_gets_its_files_and_the_others_only_with_rows(
    tmp_path: Path,
) -> None:
    backend = CsvStorageBackend(tmp_path / "data")
    backend.writer(RELEASES_SCHEMA, "P2").overwrite([release(0)])
    backend.writer(REPOS_SCHEMA, "final").overwrite([repository()])
    files = _files(backend, tmp_path, Member.P1)

    assert files["releases_P1"].write() == 0
    assert files["releases_P2"].write() == 1
    assert files["releases_P3"].write() is None
    assert files["repos_final"].write() == 1
    assert files["repos_consolidado"].write() is None
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == [
        "releases_P1.csv",
        "releases_P2.csv",
        "repos_final.csv",
    ]
