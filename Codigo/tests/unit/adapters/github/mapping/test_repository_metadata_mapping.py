import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.adapters.github.mapping.repository_metadata_mapping import (
    manifest_query_files,
    repository_metadata_from_json,
)
from revarq.domain.errors import PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

_FIXTURE = Path(__file__).parents[4] / "fixtures" / "github" / "repository_metadata.json"
_REPO = RepoId("acme", "widgets")
_MANIFESTS: dict[Language, tuple[str, ...]] = {
    Language.TYPESCRIPT: ("package.json",),
    Language.PYTHON: ("pyproject.toml", "setup.py", "setup.cfg"),
}


def _fixture() -> dict[str, object]:
    loaded: dict[str, object] = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    return loaded


def test_manifest_query_files_is_sorted_union_without_repeats() -> None:
    files = manifest_query_files(
        {
            Language.TYPESCRIPT: ("package.json", "setup.py"),
            Language.PYTHON: ("pyproject.toml", "setup.py"),
        }
    )

    assert files == ("package.json", "pyproject.toml", "setup.py")


def test_manifest_query_files_is_stable_for_full_config() -> None:
    assert manifest_query_files(_MANIFESTS) == (
        "package.json",
        "pyproject.toml",
        "setup.cfg",
        "setup.py",
    )


def test_maps_all_fields_from_fixture() -> None:
    metadata = repository_metadata_from_json(_REPO, JsonReader(_fixture()), _MANIFESTS)

    assert metadata.repo_id == _REPO
    assert metadata.stars == 4321
    assert metadata.is_fork is False
    assert metadata.is_archived is False
    assert metadata.is_mirror is True
    assert metadata.description == "A widget toolkit"
    assert metadata.primary_language == "Python"
    assert metadata.default_branch == "main"
    assert metadata.last_commit_at == datetime(2026, 2, 3, 4, 5, 6, tzinfo=UTC)
    assert metadata.merged_pr_total == 812
    assert metadata.topics == ("widgets", "python")
    assert metadata.has_build_manifest is True


def test_null_description_becomes_empty() -> None:
    node = {**_fixture(), "description": None}

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.description == ""


def test_null_primary_language_becomes_none() -> None:
    node = {**_fixture(), "primaryLanguage": None}

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.primary_language is None
    assert metadata.has_build_manifest is False


def test_manifest_of_another_language_does_not_count() -> None:
    node = {
        **_fixture(),
        "primaryLanguage": {"name": "Python"},
        "manifest_0": {"__typename": "Blob", "oid": "x"},
        "manifest_1": None,
    }

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.has_build_manifest is False


def test_manifest_that_is_a_blob_counts() -> None:
    node = {**_fixture(), "manifest_1": {"__typename": "Blob"}}

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.has_build_manifest is True


def test_manifest_that_is_a_directory_does_not_count() -> None:
    node = {**_fixture(), "manifest_1": {"__typename": "Tree"}}

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.has_build_manifest is False


def test_language_name_comparison_ignores_case() -> None:
    node = {
        **_fixture(),
        "primaryLanguage": {"name": "TypeScript"},
        "manifest_0": {"__typename": "Blob", "oid": "x"},
    }

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.has_build_manifest is True


def test_unknown_language_has_no_manifest() -> None:
    node = {**_fixture(), "primaryLanguage": {"name": "Kotlin"}}

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.has_build_manifest is False


def test_known_language_without_configured_files_has_no_manifest() -> None:
    metadata = repository_metadata_from_json(
        _REPO, JsonReader(_fixture()), {Language.PYTHON: ("pyproject.toml",)}
    )

    assert metadata.has_build_manifest is False


def test_empty_repository_is_permanent_error() -> None:
    node = {**_fixture(), "defaultBranchRef": None}

    with pytest.raises(PermanentError, match=r"^\$\.defaultBranchRef: .*no default branch"):
        repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)


def test_absent_manifest_alias_is_permanent_error_not_false() -> None:
    node = _fixture()
    del node["manifest_3"]

    with pytest.raises(PermanentError, match=r"manifest_3: missing field"):
        repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)


def test_absent_alias_is_reported_even_after_a_present_manifest() -> None:
    node = _fixture()
    del node["manifest_2"]

    with pytest.raises(PermanentError, match=r"manifest_2: missing field"):
        repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)


def test_missing_stars_is_permanent_error_with_path() -> None:
    node = _fixture()
    del node["stargazerCount"]

    with pytest.raises(PermanentError, match=r"stargazerCount"):
        repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)


def test_the_repository_identity_and_push_date_are_mapped_when_present() -> None:
    node = {
        **_fixture(),
        "pushedAt": "2026-09-22T11:29:41Z",
        "databaseId": 123456,
        "isTemplate": True,
        "diskUsage": 2048,
    }

    metadata = repository_metadata_from_json(_REPO, JsonReader(node), _MANIFESTS)

    assert metadata.pushed_at == datetime(2026, 9, 22, 11, 29, 41, tzinfo=UTC)
    assert metadata.database_id == 123456
    assert metadata.is_template is True
    assert metadata.disk_usage_kb == 2048


def test_those_fields_are_optional_in_older_responses() -> None:
    metadata = repository_metadata_from_json(_REPO, JsonReader(_fixture()), _MANIFESTS)

    assert metadata.pushed_at is None
    assert metadata.database_id is None
    assert metadata.is_template is False
