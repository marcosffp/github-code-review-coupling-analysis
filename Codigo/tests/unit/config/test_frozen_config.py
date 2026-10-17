"""`revarq.v13.toml` é a configuração congelada: editá-la sem congelar de novo quebra o teste."""

from pathlib import Path

import pytest

from revarq.config.fingerprint import config_fingerprint
from revarq.config.loader import load_config
from revarq.config.selection_config import SelectionMode
from revarq.domain.study.calendar import STUDY_CALENDAR
from revarq.domain.study.sar_weights import DEFAULT_SAR_WEIGHTS

_FROZEN = Path(__file__).resolve().parents[3] / "revarq.v13.toml"


def test_the_committed_hash_matches_the_scientific_parameters() -> None:
    config = load_config(_FROZEN)

    assert config.preflight.expected_config_hash == config_fingerprint(_FROZEN), (
        "revarq.v13.toml changed: run `uv run revarq-freeze-config --config revarq.v13.toml "
        "--write` and have the group approve the new hash"
    )
    assert config.preflight.expected_bots_hash is not None


def test_it_encodes_the_document_v1_3() -> None:
    config = load_config(_FROZEN)

    assert config.selection.resolved_mode(study_configured=True) is SelectionMode.PROTOCOL
    assert config.selection.target_approved == 1000
    assert config.study.snapshot_grid == "calendar"
    assert config.study.window_end == STUDY_CALENDAR.last_day
    assert config.study.sar_weights == DEFAULT_SAR_WEIGHTS  # H-11, aprovada pelo grupo
    thresholds = config.selection.thresholds
    assert (thresholds.min_merged_prs, thresholds.min_human_prs_structural) == (20, 30)
    assert (thresholds.n_min, thresholds.k_min) == (10, 4)
    assert thresholds.min_age_years == 2  # T7, emenda do v1.3 (2026-10-17)


def test_the_hash_does_not_depend_on_who_runs_it() -> None:
    config = load_config(_FROZEN)

    assert config.run.seed == 42
    assert len(config.config_hash) == 64


@pytest.mark.parametrize("key", ["smoke_repo", "accounts_registry"])
def test_the_per_machine_preflight_keys_are_left_for_each_member(key: str) -> None:
    text = _FROZEN.read_text(encoding="utf-8")

    assert not any(line.startswith(f"{key} =") for line in text.splitlines())
