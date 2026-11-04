from datetime import date
from pathlib import Path
from typing import Any

import pytest

from revarq.config.app_config import AppConfig, RunConfig, StorageConfig
from revarq.config.loader import load_config
from revarq.config.study_config import StudyConfig
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.models.member import Member
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE
from tests.fakes.bots_config_builders import build_bots_config, with_bots_section
from tests.fakes.criteria_config_builders import (
    build_acceptance_thresholds,
    with_criteria_section,
)
from tests.fakes.extractors_config_builders import build_extractors_config, with_extractors_section
from tests.fakes.github_config_builders import build_github_config, with_github_section
from tests.fakes.selection_config_builders import build_selection_config, with_selection_section
from tests.fakes.study_config_builders import build_study_config, with_study_section

_BASE = """
[run]
member = "P3"
data_dir = "../dados"
seed = 42

[storage]
adapter = "csv"
"""
_VALID = with_bots_section(
    with_criteria_section(
        with_selection_section(with_extractors_section(with_github_section(_BASE)))
    )
)


def _write(tmp_path: Path, content: str) -> Path:
    config_dir = tmp_path / "Codigo"
    config_dir.mkdir()
    path = config_dir / "revarq.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_all_sections(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config == AppConfig(
        run=RunConfig(member=Member.P3, data_dir=(tmp_path / "dados").resolve(), seed=42),
        storage=StorageConfig(adapter="csv"),
        github=build_github_config(),
        extractors=build_extractors_config(),
        selection=build_selection_config(),
        criteria=build_acceptance_thresholds(),
        bots=build_bots_config(),
        pr_type_table=DEFAULT_PR_TYPE_TABLE,
    )


def test_jobs_defaults_to_one_when_the_key_is_absent(tmp_path: Path) -> None:
    assert load_config(_write(tmp_path, _VALID)).run.jobs == 1


def test_jobs_is_read_from_the_run_section(tmp_path: Path) -> None:
    content = _VALID.replace("seed = 42", "seed = 42\njobs = 4")

    assert load_config(_write(tmp_path, content)).run.jobs == 4


@pytest.mark.parametrize("value", ["33", "-1", "true", '"4"', "2.5"])
def test_invalid_jobs_names_the_key(tmp_path: Path, value: str) -> None:
    content = _VALID.replace("seed = 42", f"seed = 42\njobs = {value}")

    with pytest.raises(ConfigurationError, match=r"run\.jobs"):
        load_config(_write(tmp_path, content))


def test_jobs_zero_means_automatic_and_local_workers_are_read(tmp_path: Path) -> None:
    content = _VALID.replace("seed = 42", "seed = 42\njobs = 0\nlocal_workers = 3")

    run = load_config(_write(tmp_path, content)).run

    assert (run.jobs, run.local_workers) == (0, 3)


def test_bots_extra_logins_are_loaded(tmp_path: Path) -> None:
    content = _VALID.replace("extra_logins = []", 'extra_logins = ["acme-bot", "ci"]')

    assert load_config(_write(tmp_path, content)).bots == build_bots_config("acme-bot", "ci")


def test_missing_bots_section_is_reported(tmp_path: Path) -> None:
    content = _VALID.replace("[bots]", "[other]")

    with pytest.raises(ConfigurationError, match=r"missing configuration key: bots"):
        load_config(_write(tmp_path, content))


def test_invalid_bots_login_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace("extra_logins = []", 'extra_logins = [" "]')

    with pytest.raises(ConfigurationError, match=r"bots\.extra_logins"):
        load_config(_write(tmp_path, content))


def test_pr_type_table_is_relative_to_config_file(tmp_path: Path) -> None:
    content = _VALID.replace("seed = 42", 'seed = 42\npr_type_table = "tipos/tipo_pr.toml"')
    path = _write(tmp_path, content)
    (path.parent / "tipos").mkdir()
    (path.parent / "tipos" / "tipo_pr.toml").write_text(
        '[prefixes]\n\n[labels]\nfix = ["bug"]\n', "utf-8"
    )

    table = load_config(path).pr_type_table

    assert table.labels == {PullRequestType.FIX: ("bug",)}
    assert table.title_prefixes == {}


def test_missing_pr_type_table_file_is_reported(tmp_path: Path) -> None:
    content = _VALID.replace("seed = 42", 'seed = 42\npr_type_table = "tipo_pr.toml"')

    with pytest.raises(ConfigurationError, match=r"tipo_pr\.toml"):
        load_config(_write(tmp_path, content))


def test_invalid_pr_type_table_names_the_file_and_the_key(tmp_path: Path) -> None:
    content = _VALID.replace("seed = 42", 'seed = 42\npr_type_table = "tipo_pr.toml"')
    path = _write(tmp_path, content)
    (path.parent / "tipo_pr.toml").write_text('[prefixes]\n\n[labels]\nbug = ["bug"]\n', "utf-8")

    with pytest.raises(ConfigurationError, match=r"tipo_pr\.toml.*labels\.bug"):
        load_config(path)


@pytest.mark.parametrize("value", ["", "  "])
def test_blank_pr_type_table_is_reported(tmp_path: Path, value: str) -> None:
    content = _VALID.replace("seed = 42", f'seed = 42\npr_type_table = "{value}"')

    with pytest.raises(ConfigurationError, match=r"run\.pr_type_table"):
        load_config(_write(tmp_path, content))


def test_data_dir_is_relative_to_config_file(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config.run.data_dir.is_absolute()
    assert config.run.data_dir.name == "dados"


def test_invalid_member_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"run\.member"):
        load_config(_write(tmp_path, _VALID.replace('"P3"', '"P7"')))


def test_missing_storage_section_is_reported(tmp_path: Path) -> None:
    content = _VALID.replace("[storage]", "[other]")

    with pytest.raises(ConfigurationError, match="storage"):
        load_config(_write(tmp_path, content))


def test_missing_github_section_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"missing configuration key: github"):
        load_config(_write(tmp_path, _BASE))


def test_invalid_strategy_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace('releases = "graphql"', 'releases = "soap"')

    with pytest.raises(ConfigurationError, match=r"github\.strategies\.releases"):
        load_config(_write(tmp_path, content))


def test_missing_manifest_language_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace('python = ["pyproject.toml", "setup.py", "setup.cfg"]', "")

    with pytest.raises(ConfigurationError, match=r"github\.manifest_files\.python"):
        load_config(_write(tmp_path, content))


def test_out_of_range_github_value_is_reported(tmp_path: Path) -> None:
    content = _VALID.replace("pull_request_page_size = 25", "pull_request_page_size = 500")

    with pytest.raises(ConfigurationError, match=r"github\.pull_request_page_size"):
        load_config(_write(tmp_path, content))


def test_timeout_accepts_fractional_seconds(tmp_path: Path) -> None:
    content = _VALID.replace("timeout_seconds = 30", "timeout_seconds = 2.5")

    assert load_config(_write(tmp_path, content)).github.timeout_seconds == 2.5


def test_missing_extractors_section_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"missing configuration key: extractors"):
        load_config(_write(tmp_path, with_github_section(_BASE)))


def test_missing_extractors_key_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace('git_executable = "git"', "")

    with pytest.raises(ConfigurationError, match=r"extractors\.git_executable"):
        load_config(_write(tmp_path, content))


def test_git_gate_options_are_read_from_the_extractors_section(tmp_path: Path) -> None:
    content = _VALID.replace(
        'git_executable = "git"', 'git_executable = "git"\ngit_concurrency = 4\ngit_retries = 5'
    )

    extractors = load_config(_write(tmp_path, content)).extractors

    assert (extractors.git_concurrency, extractors.git_retries) == (4, 5)


@pytest.mark.parametrize("key", ["git_concurrency", "git_retries"])
@pytest.mark.parametrize("value", ["0", "99", "true", '"2"', "2.5"])
def test_invalid_git_gate_option_names_the_key(tmp_path: Path, key: str, value: str) -> None:
    content = _VALID.replace('git_executable = "git"', f'git_executable = "git"\n{key} = {value}')

    with pytest.raises(ConfigurationError, match=rf"extractors\.{key}"):
        load_config(_write(tmp_path, content))


def test_invalid_extractors_value_is_reported(tmp_path: Path) -> None:
    content = _VALID.replace('typescript_version = "5.9.3"', 'typescript_version = "latest"')

    with pytest.raises(ConfigurationError, match=r"extractors\.typescript_version"):
        load_config(_write(tmp_path, content))


def test_missing_selection_section_is_reported(tmp_path: Path) -> None:
    content = with_criteria_section(with_extractors_section(with_github_section(_BASE)))

    with pytest.raises(ConfigurationError, match=r"missing configuration key: selection"):
        load_config(_write(tmp_path, content))


def test_invalid_selection_value_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace("search_limit = 1000", "search_limit = 5000")

    with pytest.raises(ConfigurationError, match=r"selection\.search_limit"):
        load_config(_write(tmp_path, content))


def test_selection_value_of_the_wrong_type_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace("delta_sample_size = 3", 'delta_sample_size = "3"')

    with pytest.raises(ConfigurationError, match=r"selection\.delta_sample_size"):
        load_config(_write(tmp_path, content))


def test_removed_prs_per_repo_key_is_rejected_with_the_reason(tmp_path: Path) -> None:
    content = _VALID.replace("delta_sample_size = 3", "delta_sample_size = 3\nprs_per_repo = 20")

    with pytest.raises(ConfigurationError, match=r"selection\.prs_per_repo.*census.*L1/L6/D2"):
        load_config(_write(tmp_path, content))


def test_ai_agent_logins_default_to_empty_and_are_loaded(tmp_path: Path) -> None:
    assert load_config(_write(tmp_path, _VALID)).bots.ai_agent_logins == ()
    content = _VALID.replace(
        "extra_logins = []", 'extra_logins = []\nai_agent_logins = ["my-agent"]'
    )
    other = tmp_path / "other"
    other.mkdir()

    assert load_config(_write(other, content)).bots.ai_agent_logins == ("my-agent",)


def test_extractors_timeout_accepts_fractional_seconds(tmp_path: Path) -> None:
    content = _VALID.replace("clone_timeout_seconds = 1800", "clone_timeout_seconds = 2.5")

    assert load_config(_write(tmp_path, content)).extractors.clone_timeout_seconds == 2.5


@pytest.mark.parametrize(
    ("old", "new", "first", "second"),
    [
        (
            "releases_per_repo = 6",
            "releases_per_repo = 7",
            "criteria.window_count",
            "selection.releases_per_repo",
        ),
        (
            "min_stable_releases = 6",
            "min_stable_releases = 5",
            "criteria.min_stable_releases",
            "selection.releases_per_repo",
        ),
    ],
)
def test_cross_section_inconsistency_names_both_keys(
    tmp_path: Path, old: str, new: str, first: str, second: str
) -> None:
    with pytest.raises(ConfigurationError) as raised:
        load_config(_write(tmp_path, _VALID.replace(old, new)))

    assert first in str(raised.value)
    assert second in str(raised.value)


def test_final_threshold_violation_is_reported_as_criteria(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Flaky(AcceptanceThresholds):
        def __init__(self, **values: Any) -> None:
            if len(values) > 1:
                raise ContractViolation("boom")
            super().__init__(**values)

    monkeypatch.setattr("revarq.config.loader.AcceptanceThresholds", Flaky)

    with pytest.raises(ConfigurationError, match=r"^criteria: boom"):
        load_config(_write(tmp_path, _VALID))


def test_typescript_version_is_loaded(tmp_path: Path) -> None:
    content = _VALID.replace('typescript_version = "5.9.3"', 'typescript_version = "5.8.3"')

    assert load_config(_write(tmp_path, content)).extractors.typescript_version == "5.8.3"


def test_missing_typescript_version_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace('typescript_version = "5.9.3"', "")

    with pytest.raises(ConfigurationError, match=r"extractors\.typescript_version"):
        load_config(_write(tmp_path, content))


def test_invalid_typescript_version_names_the_key(tmp_path: Path) -> None:
    content = _VALID.replace('typescript_version = "5.9.3"', 'typescript_version = "next"')

    with pytest.raises(ConfigurationError, match=r"extractors\.typescript_version"):
        load_config(_write(tmp_path, content))


@pytest.mark.parametrize("key", ["depends_jar", "depends_heap", "java_executable"])
def test_removed_java_extractor_key_is_rejected_with_the_reason(tmp_path: Path, key: str) -> None:
    content = _VALID.replace('git_executable = "git"', f'git_executable = "git"\n{key} = "x"')

    with pytest.raises(ConfigurationError, match=rf"extractors\.{key}.*Java.*L15/D1"):
        load_config(_write(tmp_path, content))


def test_java_manifest_files_key_is_rejected_with_the_reason(tmp_path: Path) -> None:
    content = _VALID.replace(
        "[github.manifest_files]", '[github.manifest_files]\njava = ["pom.xml"]'
    )

    with pytest.raises(ConfigurationError, match=r"github\.manifest_files\.java.*Java.*L15/D1"):
        load_config(_write(tmp_path, content))


def test_absent_study_section_gives_the_defaults_and_changes_nothing(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config.study == StudyConfig()
    assert config.study.window_end is None


def test_study_section_is_loaded(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, with_study_section(_VALID)))

    assert config.study == build_study_config()


def test_study_values_are_read_from_the_section(tmp_path: Path) -> None:
    content = _VALID + (
        "\n[study]\nwindow_end = 2025-03-31\nwindow_days = 60\nwindow_count = 12\n"
        "unresolved_ratio_max = 1\ndiff_local_gate_prs = 50\n"
        "diff_local_min_agreement = 0.9\nlarge_pr_files = 80\n"
    )

    assert load_config(_write(tmp_path, content)).study == StudyConfig(
        window_end=date(2025, 3, 31),
        window_days=60,
        window_count=12,
        unresolved_ratio_max=1.0,
        diff_local_gate_prs=50,
        diff_local_min_agreement=0.9,
        large_pr_files=80,
    )


def test_study_section_without_window_end_loads_and_fails_only_when_asked(
    tmp_path: Path,
) -> None:
    config = load_config(_write(tmp_path, _VALID + "\n[study]\nwindow_days = 7\n"))

    assert config.study.window_days == 7
    with pytest.raises(ConfigurationError, match=r"study\.window_end is required"):
        config.study.grid()


@pytest.mark.parametrize(
    ("line", "key"),
    [
        ('window_end = "31/12/2024"', "window_end"),
        ('window_end = "2024-13-01"', "window_end"),
        ("window_end = 2024", "window_end"),
        ("window_end = 2024-12-31T10:00:00Z", "window_end"),
        ("window_days = 0", "window_days"),
        ('window_days = "30"', "window_days"),
        ("window_count = -1", "window_count"),
        ("unresolved_ratio_max = -1", "unresolved_ratio_max"),
        ('unresolved_ratio_max = "0.3"', "unresolved_ratio_max"),
        ("diff_local_gate_prs = 0", "diff_local_gate_prs"),
        ("diff_local_min_agreement = 1.5", "diff_local_min_agreement"),
        ("large_pr_files = true", "large_pr_files"),
    ],
)
def test_invalid_study_value_names_the_key(tmp_path: Path, line: str, key: str) -> None:
    content = _VALID + f"\n[study]\n{line}\n"

    with pytest.raises(ConfigurationError, match=rf"study\.{key}"):
        load_config(_write(tmp_path, content))


def test_study_must_be_a_table(tmp_path: Path) -> None:
    content = 'study = "x"\n' + _VALID

    with pytest.raises(ConfigurationError, match=r"study must be a table"):
        load_config(_write(tmp_path, content))


def test_absent_analysis_section_gives_the_protocol_defaults(tmp_path: Path) -> None:
    config = load_config(_write(tmp_path, _VALID))

    assert config.analysis == AnalysisSettings()


def test_analysis_values_are_read_from_the_section(tmp_path: Path) -> None:
    content = _VALID + (
        "\n[analysis]\nbootstrap_replicates = 500\nreliability_min = 0.6\nmde_target = 0.2\n"
        "min_prs_per_unit = 5\ngrowth_clip_percentiles = [2.5, 97.5]\n"
    )

    assert load_config(_write(tmp_path, content)).analysis == AnalysisSettings(
        500, 0.6, 0.2, 5, (2.5, 97.5)
    )


@pytest.mark.parametrize(
    ("line", "key"),
    [
        ("bootstrap_replicates = 0", "bootstrap_replicates"),
        ('bootstrap_replicates = "2000"', "bootstrap_replicates"),
        ("reliability_min = 1.5", "reliability_min"),
        ("reliability_min = true", "reliability_min"),
        ("mde_target = 0", "mde_target"),
        ("mde_target = 1", "mde_target"),
        ("min_prs_per_unit = 0", "min_prs_per_unit"),
        ("min_prs_per_unit = 2.5", "min_prs_per_unit"),
        ("growth_clip_percentiles = [99, 1]", "growth_clip_percentiles"),
        ("growth_clip_percentiles = [1]", "growth_clip_percentiles"),
        ('growth_clip_percentiles = ["1", "99"]', "growth_clip_percentiles"),
        ("growth_clip_percentiles = 99", "growth_clip_percentiles"),
    ],
)
def test_invalid_analysis_value_names_the_key(tmp_path: Path, line: str, key: str) -> None:
    content = _VALID + f"\n[analysis]\n{line}\n"

    with pytest.raises(ConfigurationError, match=rf"analysis\.{key}"):
        load_config(_write(tmp_path, content))
