from collections import Counter

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.sampling.seeded_sampler import SeededSampler
from revarq.domain.sampling.window_quota_sampler import WindowQuotaSampler


def _window_items(window: int, count: int) -> list[str]:
    return [f"w{window}-{n}" for n in range(count)]


def _sampler() -> WindowQuotaSampler:
    return WindowQuotaSampler(SeededSampler(42))


def _by_window(counts: list[int]) -> dict[WindowIndex, list[str]]:
    return {WindowIndex(i + 1): _window_items(i + 1, c) for i, c in enumerate(counts)}


def test_even_quota_per_window() -> None:
    result = _sampler().sample(_by_window([10] * 5), 20)

    per_window = Counter(item.split("-")[0] for item in result)
    assert len(result) == 20
    assert set(per_window.values()) == {4}


def test_small_window_is_completed_from_leftovers() -> None:
    result = _sampler().sample(_by_window([10, 1, 10, 10, 10]), 20)

    assert len(result) == 20
    assert len(set(result)) == 20
    assert sum(item.startswith("w2-") for item in result) == 1


def test_total_greater_than_available_returns_all() -> None:
    by_window = _by_window([3, 2])

    result = _sampler().sample(by_window, 50)

    assert sorted(result) == sorted(_window_items(1, 3) + _window_items(2, 2))


def test_is_deterministic() -> None:
    by_window = _by_window([10] * 5)

    assert _sampler().sample(by_window, 20) == _sampler().sample(by_window, 20)


def test_has_no_duplicates_with_remainder() -> None:
    result = _sampler().sample(_by_window([10] * 3), 20)

    assert len(result) == len(set(result)) == 20


def test_empty_mapping_returns_empty() -> None:
    assert _sampler().sample({}, 10) == []


def test_windows_are_processed_in_index_order() -> None:
    ordered = _by_window([10] * 3)
    reversed_mapping = dict(reversed(list(ordered.items())))

    assert _sampler().sample(ordered, 9) == _sampler().sample(reversed_mapping, 9)


def test_equal_items_in_different_windows_are_kept_distinct() -> None:
    by_window = {WindowIndex(1): ["x", "x"], WindowIndex(2): ["x", "x"]}

    assert _sampler().sample(by_window, 4) == ["x", "x", "x", "x"]


def test_equal_size_windows_do_not_pick_the_same_positions() -> None:
    by_window = {WindowIndex(n): list(range(100)) for n in (1, 2, 3)}

    result = _sampler().sample(by_window, 30)

    assert result[:10] != result[10:20]
    assert result[10:20] != result[20:30]


def test_negative_total_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        _sampler().sample(_by_window([5]), -1)
