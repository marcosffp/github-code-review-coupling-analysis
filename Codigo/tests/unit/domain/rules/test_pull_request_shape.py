import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.rules.pull_request_shape import LARGE_PULL_REQUEST_FILES, is_large, is_stacked


@pytest.mark.parametrize(
    ("base", "default", "expected"),
    [
        ("main", "main", False),
        ("feature/a", "main", True),
        ("Main", "main", True),
        ("release/1.x", "main", True),
    ],
)
def test_is_stacked(base: str, default: str, expected: bool) -> None:
    assert is_stacked(base, default) is expected


def test_is_stacked_rejects_blank_branches() -> None:
    with pytest.raises(ContractViolation):
        is_stacked(" ", "main")
    with pytest.raises(ContractViolation):
        is_stacked("main", "")


@pytest.mark.parametrize(
    ("count", "expected"), [(0, False), (99, False), (100, True), (3000, True)]
)
def test_is_large(count: int, expected: bool) -> None:
    assert is_large(count) is expected


def test_threshold_and_validation() -> None:
    assert LARGE_PULL_REQUEST_FILES == 100
    with pytest.raises(ContractViolation):
        is_large(-1)


@pytest.mark.parametrize(("count", "expected"), [(49, False), (50, True), (51, True)])
def test_the_threshold_can_be_configured(count: int, expected: bool) -> None:
    assert is_large(count, 50) is expected
