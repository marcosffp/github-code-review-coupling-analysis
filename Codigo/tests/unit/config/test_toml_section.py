from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from revarq.config.toml_section import TomlSection
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member


def _section() -> TomlSection:
    return TomlSection(
        "",
        {
            "run": {"member": "P2", "seed": 42, "ratio": 0.5, "flag": True},
            "bots": {"extra_logins": ["dependabot", "renovate"]},
        },
    )


def test_reads_typed_values() -> None:
    run = _section().section("run")

    assert run.string("member") == "P2"
    assert run.integer("seed") == 42
    assert run.number("ratio") == 0.5
    assert run.number("seed") == 42.0
    assert run.member("member") is Member.P2
    assert _section().section("bots").string_list("extra_logins") == ("dependabot", "renovate")


def test_has_reports_presence() -> None:
    assert _section().has("run") is True
    assert _section().has("github") is False


def test_missing_key_reports_full_path() -> None:
    with pytest.raises(ConfigurationError, match=r"run\.data_dir"):
        _section().section("run").string("data_dir")


@pytest.mark.parametrize(
    ("getter", "key"),
    [("string", "seed"), ("integer", "flag"), ("number", "flag"), ("integer", "member")],
)
def test_wrong_type_is_rejected(getter: str, key: str) -> None:
    run = _section().section("run")

    with pytest.raises(ConfigurationError, match=rf"run\.{key}"):
        getattr(run, getter)(key)


def test_string_list_rejects_non_strings() -> None:
    section = TomlSection("bots", {"extra_logins": ["ok", 3]})

    with pytest.raises(ConfigurationError, match=r"bots\.extra_logins"):
        section.string_list("extra_logins")


def test_number_list_reads_integers_and_floats_as_floats() -> None:
    section = TomlSection("analysis", {"clip": [1, 99.5]})

    assert section.number_list("clip") == (1.0, 99.5)


@pytest.mark.parametrize("value", [[1, "2"], [True, 2], "1,2", 5])
def test_number_list_rejects_anything_but_a_list_of_numbers(value: object) -> None:
    section = TomlSection("analysis", {"clip": value})

    with pytest.raises(ConfigurationError, match=r"analysis\.clip must be a list of numbers"):
        section.number_list("clip")


def test_choice_lists_allowed_values() -> None:
    section = TomlSection("run", {"language": "cobol"})

    with pytest.raises(ConfigurationError, match="typescript, python"):
        section.choice("language", Language)


def test_load_reads_file(tmp_path: Path) -> None:
    path = tmp_path / "revarq.toml"
    path.write_text('[run]\nmember = "P1"\n', encoding="utf-8")

    assert TomlSection.load(path).section("run").string("member") == "P1"


def test_load_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="not found"):
        TomlSection.load(tmp_path / "missing.toml")


def test_load_reports_invalid_toml(tmp_path: Path) -> None:
    path = tmp_path / "revarq.toml"
    path.write_text("[run\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="invalid TOML"):
        TomlSection.load(path)


def test_load_reports_unreadable_path(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        TomlSection.load(tmp_path)


def test_load_reports_undecodable_file(tmp_path: Path) -> None:
    file = tmp_path / "bad.toml"
    file.write_bytes(b'name = "\xff\xfe"\n')

    with pytest.raises(ConfigurationError):
        TomlSection.load(file)


def test_key_names_lists_the_entries_in_file_order() -> None:
    assert _section().key_names() == ("run", "bots")
    assert _section().section("run").key_names() == ("member", "seed", "ratio", "flag")


@pytest.mark.parametrize(
    "value", [date(2024, 12, 31), "2024-12-31"], ids=["native-date", "iso-string"]
)
def test_iso_date_accepts_a_date_or_an_iso_string(value: object) -> None:
    section = TomlSection("study", {"window_end": value})

    assert section.iso_date("window_end") == date(2024, 12, 31)


@pytest.mark.parametrize(
    "value",
    ["31/12/2024", "2024-13-01", "2024-02-30", "20241231", "2024-12-31T00:00:00Z", 2024, True],
)
def test_iso_date_rejects_anything_else(value: object) -> None:
    with pytest.raises(ConfigurationError, match=r"study\.window_end must be an ISO date"):
        TomlSection("study", {"window_end": value}).iso_date("window_end")


def test_iso_date_rejects_a_toml_datetime() -> None:
    with pytest.raises(ConfigurationError, match=r"study\.window_end"):
        TomlSection("study", {"window_end": datetime(2024, 12, 31, tzinfo=UTC)}).iso_date(
            "window_end"
        )


def test_iso_date_of_a_missing_key_reports_the_path() -> None:
    with pytest.raises(ConfigurationError, match=r"missing configuration key: study\.window_end"):
        TomlSection("study", {}).iso_date("window_end")


def test_member_and_members_are_validated_names() -> None:
    section = TomlSection("run", {"member": "ana", "members": ["ana", "bia-2"]})

    assert section.member("member") == Member("ana")
    assert section.members("members") == (Member("ana"), Member("bia-2"))


@pytest.mark.parametrize("value", ["", "9ana", "a b", "x" * 33])
def test_member_rejects_invalid_names(value: str) -> None:
    with pytest.raises(ConfigurationError, match=r"run\.member"):
        TomlSection("run", {"member": value}).member("member")


def test_members_rejects_repeated_names() -> None:
    with pytest.raises(ConfigurationError, match=r"run\.members must not repeat"):
        TomlSection("run", {"members": ["a", "a"]}).members("members")
