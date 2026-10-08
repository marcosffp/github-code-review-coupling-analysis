from collections import Counter

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.size_band import SizeBand
from revarq.domain.sampling.gate_sample import GateCandidate, select_gate_sample
from revarq.domain.sampling.seeded_sampler import SeededSampler

_REPO = RepoId("acme", "lib")
_OTHER = RepoId("acme", "app")


def _candidates(
    count: int, *, window: int = 1, band: SizeBand = SizeBand.SMALL, repo: RepoId = _REPO
) -> list[GateCandidate]:
    return [GateCandidate(repo, number, window, band) for number in range(1, count + 1)]


def _strata(chosen: list[GateCandidate]) -> Counter[tuple[int, SizeBand]]:
    return Counter((item.window, item.band) for item in chosen)


def test_the_sample_has_the_requested_size_and_only_candidates() -> None:
    pool = _candidates(30)

    chosen = select_gate_sample(pool, 10, SeededSampler(42))

    assert len(chosen) == 10
    assert set(chosen) <= set(pool)


def test_fewer_candidates_than_the_size_returns_all_of_them() -> None:
    pool = _candidates(4)

    assert set(select_gate_sample(pool, 10, SeededSampler(42))) == set(pool)


def test_the_same_seed_gives_the_same_sample_whatever_the_input_order() -> None:
    pool = _candidates(40) + _candidates(40, window=2, repo=_OTHER)

    first = select_gate_sample(pool, 12, SeededSampler(42))
    shuffled = select_gate_sample(list(reversed(pool)), 12, SeededSampler(42))

    assert first == shuffled
    assert first == select_gate_sample(pool, 12, SeededSampler(42))


def test_another_seed_gives_another_sample() -> None:
    pool = _candidates(60)

    assert select_gate_sample(pool, 10, SeededSampler(42)) != select_gate_sample(
        pool, 10, SeededSampler(43)
    )


def test_every_window_and_size_band_is_represented_before_any_is_repeated() -> None:
    pool = [
        candidate
        for window in (1, 2, 3)
        for band in SizeBand
        for candidate in _candidates(20, window=window, band=band)
    ]

    chosen = select_gate_sample(pool, 9, SeededSampler(42))

    assert set(_strata(chosen).values()) == {1}
    assert len(_strata(chosen)) == 9


def test_a_small_stratum_is_taken_whole_and_the_rest_goes_to_the_others() -> None:
    pool = _candidates(1, window=1) + _candidates(50, window=2)

    chosen = select_gate_sample(pool, 11, SeededSampler(42))

    assert _strata(chosen) == {(1, SizeBand.SMALL): 1, (2, SizeBand.SMALL): 10}


def test_the_output_is_ordered_by_repository_and_number() -> None:
    pool = _candidates(20) + _candidates(20, repo=_OTHER)

    chosen = select_gate_sample(pool, 10, SeededSampler(42))

    assert chosen == sorted(chosen, key=lambda item: (item.repo.value, item.pr_id))


def test_a_negative_size_is_refused() -> None:
    with pytest.raises(ContractViolation):
        select_gate_sample(_candidates(3), -1, SeededSampler(42))
