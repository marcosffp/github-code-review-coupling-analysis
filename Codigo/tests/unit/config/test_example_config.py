from datetime import date
from pathlib import Path

from revarq.config.loader import load_config
from revarq.config.study_config import StudyConfig
from revarq.domain.inference.analysis_settings import AnalysisSettings
from revarq.domain.models.member import Member
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE
from tests.fakes.bots_config_builders import build_bots_config
from tests.fakes.criteria_config_builders import build_acceptance_thresholds
from tests.fakes.extractors_config_builders import build_extractors_config
from tests.fakes.github_config_builders import build_github_config
from tests.fakes.selection_config_builders import build_selection_config
from tests.fakes.study_config_builders import build_study_config

_EXAMPLE = Path(__file__).resolve().parents[3] / "revarq.example.toml"


def test_example_config_is_valid() -> None:
    config = load_config(_EXAMPLE)

    assert config.run.member is Member.P1
    assert config.run.seed == 42
    assert config.storage.adapter == "sqlite"


def test_example_does_not_point_at_the_pilot_data_directory() -> None:
    assert load_config(_EXAMPLE).run.data_dir.name == "dados_coleta"


def test_example_github_section_uses_the_documented_defaults() -> None:
    assert load_config(_EXAMPLE).github == build_github_config()


def test_example_extractors_section_uses_the_documented_defaults() -> None:
    assert load_config(_EXAMPLE).extractors == build_extractors_config()


def test_example_selection_section_uses_the_documented_defaults() -> None:
    assert load_config(_EXAMPLE).selection == build_selection_config()


def test_example_criteria_section_uses_the_documented_defaults() -> None:
    assert load_config(_EXAMPLE).criteria == build_acceptance_thresholds()


def test_example_bots_section_uses_the_documented_defaults() -> None:
    assert load_config(_EXAMPLE).bots == build_bots_config()


def test_example_without_pr_type_table_uses_the_default_table() -> None:
    assert load_config(_EXAMPLE).pr_type_table == DEFAULT_PR_TYPE_TABLE


def test_example_pins_the_typescript_version() -> None:
    assert load_config(_EXAMPLE).extractors.typescript_version == "5.9.3"


def test_example_run_section_documents_jobs() -> None:
    assert load_config(_EXAMPLE).run.jobs == 1


def test_example_study_section_is_commented_out_so_the_pilot_is_unchanged() -> None:
    config = load_config(_EXAMPLE)

    assert config.study.window_end is None
    assert config.study == StudyConfig()


def test_example_study_section_documents_the_calibration_marks() -> None:
    text = _EXAMPLE.read_text(encoding="utf-8")

    assert "# [study]" in text
    assert text.count("[calibrar]") >= 4


def test_uncommenting_the_example_study_section_gives_the_documented_defaults(
    tmp_path: Path,
) -> None:
    text = _EXAMPLE.read_text(encoding="utf-8")
    start = text.index("# [study]")
    block = text[start:]
    uncommented = "\n".join(
        line[2:] if line.startswith("# ") else line for line in block.splitlines()
    )
    path = tmp_path / "revarq.toml"
    path.write_text(text[:start] + uncommented, encoding="utf-8")

    config = load_config(path)

    assert config.study == build_study_config(window_end=date(2026, 10, 23))
    assert config.analysis == AnalysisSettings()


def test_example_analysis_section_is_commented_out_and_documents_the_gates() -> None:
    text = _EXAMPLE.read_text(encoding="utf-8")

    assert load_config(_EXAMPLE).analysis == AnalysisSettings()
    assert "# [analysis]" in text
    assert "G8" in text
    assert "G10" in text
