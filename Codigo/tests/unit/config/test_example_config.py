from pathlib import Path

from revarq.config.loader import load_config
from revarq.domain.models.member import Member
from revarq.domain.rules.pull_request_type_table import DEFAULT_PR_TYPE_TABLE
from tests.fakes.bots_config_builders import build_bots_config
from tests.fakes.criteria_config_builders import build_acceptance_thresholds
from tests.fakes.extractors_config_builders import build_extractors_config
from tests.fakes.github_config_builders import build_github_config
from tests.fakes.selection_config_builders import build_selection_config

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
