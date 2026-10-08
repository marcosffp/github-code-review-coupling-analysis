from pathlib import Path

import pytest

from revarq.config.data_paths import DataPaths
from revarq.domain.models.member import Member

_ROOT = Path("/projeto/dados")


@pytest.mark.parametrize(
    ("name", "folder"),
    [
        ("raw", "brutos"),
        ("data", "dados"),
        ("metrics", "metricas"),
        ("analysis", "analise"),
        ("charts", "graficos"),
        ("logs", "logs"),
        ("work", "work"),
        ("modules", "modulos"),
    ],
)
def test_folders_live_under_the_root(name: str, folder: str) -> None:
    assert getattr(DataPaths(_ROOT), name) == _ROOT / folder


def test_exposes_the_root() -> None:
    assert DataPaths(_ROOT).root == _ROOT


@pytest.mark.parametrize("member", list(Member))
def test_log_file_is_per_member(member: Member) -> None:
    assert DataPaths(_ROOT).log_file(member) == _ROOT / "logs" / f"execucao_{member.value}.log"


@pytest.mark.parametrize("member", list(Member))
def test_validation_report_is_per_member(member: Member) -> None:
    expected = _ROOT / "logs" / f"validacao_{member.value}.txt"

    assert DataPaths(_ROOT).validation_report(member) == expected


@pytest.mark.parametrize("member", list(Member))
def test_justifications_are_per_member(member: Member) -> None:
    expected = _ROOT / "logs" / f"justificativas_{member.value}.txt"

    assert DataPaths(_ROOT).justifications(member) == expected


@pytest.mark.parametrize("member", list(Member))
def test_extractability_report_is_per_member(member: Member) -> None:
    expected = _ROOT / "logs" / f"extratibilidade_{member.value}.csv"

    assert DataPaths(_ROOT).extractability(member) == expected
