from pathlib import Path

import pytest

from revarq.config.app_config import RunConfig
from revarq.config.loader import load_config
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member
from tests.fakes.app_config_builders import EXAMPLE_CONFIG


def _write(tmp_path: Path, member: str, members: str | None) -> Path:
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    line = f'member = "{member}"' + ("" if members is None else f"\nmembers = {members}")
    text = text.replace('member = "P1"', line, 1)
    path = tmp_path / "revarq.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_members_default_to_p1_through_p6(tmp_path: Path) -> None:
    run = load_config(_write(tmp_path, "P1", None)).run

    assert run.members == tuple(Member)


def test_configured_members_replace_the_defaults(tmp_path: Path) -> None:
    run = load_config(_write(tmp_path, "ana", '["ana", "bia", "caio"]')).run

    assert run.member == Member("ana")
    assert run.members == (Member("ana"), Member("bia"), Member("caio"))


@pytest.mark.parametrize(
    ("member", "members", "message"),
    [
        ("ana", '["bia"]', r"run\.member 'ana' is not one of run\.members"),
        ("P7", None, r"run\.member 'P7' is not one of run\.members"),
        ("ana", '["ana", "ana"]', r"run\.members must not repeat"),
        ("ana", '["ana", "9b"]', r"run\.members"),
        ("ana", "[]", r"run\.members must not be empty"),
    ],
)
def test_invalid_members_are_configuration_errors(
    tmp_path: Path, member: str, members: str | None, message: str
) -> None:
    with pytest.raises(ConfigurationError, match=message):
        load_config(_write(tmp_path, member, members))


def test_run_config_checks_the_running_member_is_in_the_group(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        RunConfig(Member("ana"), tmp_path, 42, members=(Member.P1,))
