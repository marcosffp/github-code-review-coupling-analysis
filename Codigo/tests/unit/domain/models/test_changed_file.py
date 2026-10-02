import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.changed_file import ChangedFile


def test_changed_lines_sums_additions_and_deletions() -> None:
    assert ChangedFile("a.py", 3, 2).changed_lines == 5


def test_rejects_negative_additions() -> None:
    with pytest.raises(ContractViolation):
        ChangedFile("a.py", -1, 0)


def test_rejects_negative_deletions() -> None:
    with pytest.raises(ContractViolation):
        ChangedFile("a.py", 0, -1)


@pytest.mark.parametrize("path", ["", "  "])
def test_rejects_blank_path(path: str) -> None:
    with pytest.raises(ContractViolation):
        ChangedFile(path, 1, 0)
