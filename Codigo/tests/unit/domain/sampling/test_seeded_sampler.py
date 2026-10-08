import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.sampling.seeded_sampler import SeededSampler

_ITEMS = list(range(100))


def test_same_input_gives_same_output() -> None:
    assert SeededSampler(42).sample(_ITEMS, 10) == SeededSampler(42).sample(_ITEMS, 10)


def test_repeated_calls_on_same_instance_are_identical() -> None:
    sampler = SeededSampler(42)

    assert sampler.sample(_ITEMS, 10) == sampler.sample(_ITEMS, 10)


def test_different_seeds_give_different_outputs() -> None:
    assert SeededSampler(1).sample(_ITEMS, 10) != SeededSampler(2).sample(_ITEMS, 10)


def test_k_greater_than_total_returns_all_items() -> None:
    result = SeededSampler(42).sample([1, 2, 3], 10)

    assert sorted(result) == [1, 2, 3]


def test_k_zero_returns_empty() -> None:
    assert SeededSampler(42).sample(_ITEMS, 0) == []


def test_negative_k_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        SeededSampler(42).sample(_ITEMS, -1)


def test_does_not_mutate_input() -> None:
    items = list(range(20))

    SeededSampler(42).sample(items, 5)

    assert items == list(range(20))


def test_result_has_k_unique_items() -> None:
    result = SeededSampler(42).sample(_ITEMS, 30)

    assert len(result) == len(set(result)) == 30


def test_derive_is_deterministic() -> None:
    first = SeededSampler(42).derive("W1").sample(_ITEMS, 10)

    assert first == SeededSampler(42).derive("W1").sample(_ITEMS, 10)


def test_derive_with_different_labels_gives_different_draws() -> None:
    base = SeededSampler(42)

    assert base.derive("W1").sample(_ITEMS, 10) != base.derive("W2").sample(_ITEMS, 10)


def test_derive_differs_from_parent() -> None:
    assert SeededSampler(42).derive("W1").sample(_ITEMS, 10) != SeededSampler(42).sample(_ITEMS, 10)


def test_derive_follows_the_parent_seed() -> None:
    first = SeededSampler(1).derive("W1").sample(_ITEMS, 10)

    assert first != SeededSampler(2).derive("W1").sample(_ITEMS, 10)
