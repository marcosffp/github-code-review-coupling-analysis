from pathlib import Path

import pytest

from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError
from revarq.domain.study.sar_weights import DEFAULT_SAR_WEIGHTS, SAR_FACTORS

_EXAMPLE = Path(__file__).parents[3] / "revarq.example.toml"
_JUSTIFICATIONS = "\n".join(f'{factor} = "porque {factor}"' for factor in SAR_FACTORS)


def _config(tmp_path: Path, study: str) -> Path:
    base = _EXAMPLE.read_text(encoding="utf-8")
    start = base.index("# [study]")
    path = tmp_path / "revarq.toml"
    path.write_text(base[:start] + study, encoding="utf-8")
    return path


def test_without_the_sar_section_the_declared_weights_apply(tmp_path: Path) -> None:
    config = load_config(_config(tmp_path, '[study]\nwindow_end = "2026-10-23"\n'))

    assert config.study.sar_weights == DEFAULT_SAR_WEIGHTS


def test_the_sar_section_replaces_the_weights_and_keeps_the_justifications(
    tmp_path: Path,
) -> None:
    study = (
        '[study]\nwindow_end = "2026-10-23"\n[study.sar]\n'
        "comments = 0.1\niterations = 0.2\ncoverage = 0.3\nreviewers = 0.4\n"
        f"[study.sar.justifications]\n{_JUSTIFICATIONS}\n"
    )

    weights = load_config(_config(tmp_path, study)).study.sar_weights

    assert weights.as_tuple() == (0.1, 0.2, 0.3, 0.4)
    assert weights.justifications["coverage"] == "porque coverage"


def test_weights_without_justifications_are_refused(tmp_path: Path) -> None:
    study = (
        '[study]\nwindow_end = "2026-10-23"\n[study.sar]\n'
        "comments = 0.25\niterations = 0.25\ncoverage = 0.25\nreviewers = 0.25\n"
    )

    with pytest.raises(ConfigurationError, match="justifications"):
        load_config(_config(tmp_path, study))


def test_weights_that_do_not_sum_to_one_are_refused(tmp_path: Path) -> None:
    study = (
        '[study]\nwindow_end = "2026-10-23"\n[study.sar]\n'
        "comments = 0.5\niterations = 0.25\ncoverage = 0.25\nreviewers = 0.25\n"
        f"[study.sar.justifications]\n{_JUSTIFICATIONS}\n"
    )

    with pytest.raises(ConfigurationError, match="sum to 1"):
        load_config(_config(tmp_path, study))
