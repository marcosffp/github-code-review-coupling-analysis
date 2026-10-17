import tomllib
from pathlib import Path

import pytest

from revarq.cli.freeze_config import main as freeze
from revarq.config.fingerprint import config_fingerprint, with_frozen_hashes
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError
from tests.fakes.app_config_builders import EXAMPLE_CONFIG

_STUDY = '\n[study]\nwindow_end = "2026-10-23"\nsnapshot_grid = "calendar"\n'
_FACTORS = ("comments", "iterations", "coverage", "reviewers")


def _write(
    tmp_path: Path, extra: str = "", *, member: str = "P1", name: str = "revarq.toml"
) -> Path:
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8").replace(
        'member = "P1"', f'member = "{member}"'
    )
    path = tmp_path / name
    path.write_text(text + _STUDY + extra, encoding="utf-8")
    return path


def test_the_same_science_gives_the_same_hash_on_every_machine(tmp_path: Path) -> None:
    first = _write(tmp_path, member="P1", name="a.toml")
    second = _write(tmp_path, member="P4", name="b.toml")
    second.write_text(
        second.read_text(encoding="utf-8").replace('data_dir = "', 'data_dir = "outro/'),
        encoding="utf-8",
    )

    assert config_fingerprint(first) == config_fingerprint(second)
    assert load_config(first).config_hash == load_config(second).config_hash


def test_writing_the_hash_into_the_file_does_not_change_it(tmp_path: Path) -> None:
    path = _write(tmp_path)
    before = config_fingerprint(path)

    path.write_text(with_frozen_hashes(path.read_text(encoding="utf-8"), before, "b" * 64))

    assert config_fingerprint(path) == before


@pytest.mark.parametrize(
    "change",
    [
        ('window_end = "2026-10-23"', 'window_end = "2026-10-22"'),
        ('snapshot_grid = "calendar"', 'snapshot_grid = "legacy"'),
        ("seed = 42", "seed = 43"),
    ],
)
def test_a_scientific_change_changes_the_hash(tmp_path: Path, change: tuple[str, str]) -> None:
    path = _write(tmp_path)
    before = config_fingerprint(path)
    text = path.read_text(encoding="utf-8")
    assert change[0] in text

    path.write_text(text.replace(*change), encoding="utf-8")

    assert config_fingerprint(path) != before


def test_the_sar_weights_are_part_of_the_freeze(tmp_path: Path) -> None:
    default = config_fingerprint(_write(tmp_path, name="a.toml"))
    weights = (
        "[study.sar]\ncomments = 0.25\niterations = 0.25\ncoverage = 0.25\nreviewers = 0.25\n"
        "[study.sar.justifications]\n" + "".join(f'{f} = "motivo"\n' for f in _FACTORS)
    )
    other = config_fingerprint(_write(tmp_path, weights, name="b.toml"))

    assert default != other


def test_operational_changes_do_not_change_the_hash(tmp_path: Path) -> None:
    path = _write(tmp_path)
    before = config_fingerprint(path)

    path.write_text(path.read_text(encoding="utf-8").replace("jobs = 1", "jobs = 8"), "utf-8")

    assert config_fingerprint(path) == before


def test_the_walk_batch_floor_is_operational_and_never_changes_the_hash(tmp_path: Path) -> None:
    path = _write(tmp_path)
    before = config_fingerprint(path)

    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "delta_sample_size = 3", "delta_sample_size = 3\nwalk_batch_floor = 100", 1
        ),
        encoding="utf-8",
    )

    assert config_fingerprint(path) == before  # tamanho de lote: cota de trabalho, fora do hash


def test_the_partition_margin_is_operational_but_the_rest_of_the_selection_is_not(
    tmp_path: Path,
) -> None:
    path = _write(tmp_path)
    text = path.read_text(encoding="utf-8").replace(
        "# partition_margin = 0.25", "partition_margin = 0.25"
    )
    path.write_text(text, encoding="utf-8")
    before = config_fingerprint(path)

    path.write_text(text.replace("partition_margin = 0.25", "partition_margin = 0.9"), "utf-8")
    assert config_fingerprint(path) == before  # cota de trabalho da máquina: fora do hash

    path.write_text(
        text.replace("starters_per_language = 20", "starters_per_language = 21"), "utf-8"
    )
    assert config_fingerprint(path) != before  # o resto da seleção é científico


def test_invalid_toml_is_a_configuration_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text("[run\n", encoding="utf-8")

    with pytest.raises(ConfigurationError):
        config_fingerprint(path)


def test_the_frozen_hashes_replace_existing_keys_and_add_missing_ones() -> None:
    text = (
        '[run]\nx = 1\n\n[preflight]\nexpected_config_hash = "old"\nsmoke_repo = "a__b"\n\n'
        "[other]\ny = 2\n"
    )

    result = with_frozen_hashes(text, "c" * 64, "d" * 64)

    parsed = tomllib.loads(result)
    assert parsed["preflight"] == {
        "expected_config_hash": "c" * 64,
        "expected_bots_hash": "d" * 64,
        "smoke_repo": "a__b",
    }
    assert parsed["other"] == {"y": 2}
    assert with_frozen_hashes(result, "c" * 64, "d" * 64) == result  # idempotente


def test_without_a_preflight_section_one_is_created_at_the_end() -> None:
    parsed = tomllib.loads(with_frozen_hashes("[run]\nx = 1\n", "c" * 64, "d" * 64))

    assert parsed["preflight"]["expected_config_hash"] == "c" * 64


def test_the_command_prints_and_writes_the_hashes_and_the_preflight_accepts_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _write(tmp_path)

    assert freeze(["--config", str(path)]) == 0
    assert "not written" in capsys.readouterr().out
    assert load_config(path).preflight.expected_config_hash is None

    assert freeze(["--config", str(path), "--write"]) == 0

    config = load_config(path)
    assert config.preflight.expected_config_hash == config_fingerprint(path)
    assert config.preflight.expected_config_hash == config.config_hash  # o Preflight confere isto
    assert len(config.preflight.expected_bots_hash or "") == 64


def test_the_extractor_versions_are_scientific_but_their_paths_and_timeouts_are_not(
    tmp_path: Path,
) -> None:
    path = _write(tmp_path)
    before = config_fingerprint(path)
    text = path.read_text(encoding="utf-8")

    path.write_text(text.replace("command_timeout_seconds = ", "command_timeout_seconds = 1", 1))
    assert config_fingerprint(path) == before  # operacional

    pinned = next(
        line for line in text.splitlines() if line.startswith("dependency_cruiser_version")
    )
    path.write_text(text.replace(pinned, 'dependency_cruiser_version = "99.0.0"'))
    assert config_fingerprint(path) != before  # muda as arestas medidas
