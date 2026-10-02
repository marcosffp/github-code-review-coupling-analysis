from pathlib import Path

import pytest

from revarq.config.pr_type_table_loader import load_pr_type_table
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE

_EXAMPLE = Path(__file__).resolve().parents[3] / "tipo_pr.example.toml"


def _write(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "tipo_pr.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_builds_the_table_from_the_file(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        '[prefixes]\nfeat = ["Feat", "add"]\nfix = ["fix"]\n\n[labels]\nfix = ["bug"]\n',
    )

    table = load_pr_type_table(path)

    assert table.title_prefixes == {
        PullRequestType.FEAT: ("feat", "add"),
        PullRequestType.FIX: ("fix",),
    }
    assert table.labels == {PullRequestType.FIX: ("bug",)}


@pytest.mark.parametrize("missing", ["prefixes", "labels"])
def test_missing_section_names_the_file_and_the_section(tmp_path: Path, missing: str) -> None:
    present = "labels" if missing == "prefixes" else "prefixes"
    path = _write(tmp_path, f'[{present}]\nchore = ["ci"]\n')

    with pytest.raises(ConfigurationError, match=rf"tipo_pr\.toml.*{missing}"):
        load_pr_type_table(path)


@pytest.mark.parametrize("section", ["prefixes", "labels"])
@pytest.mark.parametrize("key", ["docs", "other"])
def test_unknown_type_names_the_file_and_the_key(tmp_path: Path, section: str, key: str) -> None:
    path = _write(
        tmp_path,
        f'[{section}]\n{key} = ["x"]\n\n[{"labels" if section == "prefixes" else "prefixes"}]\n',
    )

    with pytest.raises(ConfigurationError, match=rf"tipo_pr\.toml.*{section}\.{key}"):
        load_pr_type_table(path)


@pytest.mark.parametrize("section", ["prefixes", "labels"])
def test_term_in_two_types_names_both_keys(tmp_path: Path, section: str) -> None:
    other = "labels" if section == "prefixes" else "prefixes"
    path = _write(
        tmp_path, f'[{section}]\nfeat = ["add"]\nfix = ["ADD"]\n\n[{other}]\nfeat = ["x"]\n'
    )

    with pytest.raises(
        ConfigurationError,
        match=rf"tipo_pr\.toml.*{section}\.fix: 'add' already used by {section}\.feat",
    ):
        load_pr_type_table(path)


def test_same_term_in_two_sections_is_allowed(tmp_path: Path) -> None:
    path = _write(tmp_path, '[prefixes]\nfeat = ["add"]\n\n[labels]\nfix = ["add"]\n')

    assert load_pr_type_table(path).labels == {PullRequestType.FIX: ("add",)}


def test_repeated_term_in_one_type_is_reported(tmp_path: Path) -> None:
    path = _write(tmp_path, '[prefixes]\nfeat = ["add", "Add"]\n\n[labels]\n')

    with pytest.raises(ConfigurationError, match=r"tipo_pr\.toml.*prefixes\.feat.*'add'"):
        load_pr_type_table(path)


def test_unknown_section_is_reported(tmp_path: Path) -> None:
    path = _write(tmp_path, '[prefixes]\n\n[labels]\n\n[label]\nfix = ["bug"]\n')

    with pytest.raises(ConfigurationError, match=r"tipo_pr\.toml.*label"):
        load_pr_type_table(path)


def test_wrong_value_type_names_the_file_and_the_key(tmp_path: Path) -> None:
    path = _write(tmp_path, '[prefixes]\nfeat = "feat"\n\n[labels]\n')

    with pytest.raises(ConfigurationError, match=r"tipo_pr\.toml.*prefixes\.feat"):
        load_pr_type_table(path)


@pytest.mark.parametrize("term", ["", "  "])
def test_blank_term_is_reported(tmp_path: Path, term: str) -> None:
    path = _write(tmp_path, f'[prefixes]\n\n[labels]\nfix = ["{term}"]\n')

    with pytest.raises(ConfigurationError, match=r"tipo_pr\.toml.*labels\.fix"):
        load_pr_type_table(path)


def test_missing_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="not found"):
        load_pr_type_table(tmp_path / "missing.toml")


def test_example_equals_the_default_table() -> None:
    assert load_pr_type_table(_EXAMPLE) == DEFAULT_PR_TYPE_TABLE
