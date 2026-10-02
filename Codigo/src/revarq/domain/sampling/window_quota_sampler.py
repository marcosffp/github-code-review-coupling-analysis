"""Sorteio de N itens distribuídos em cotas iguais entre as janelas."""

from collections.abc import Mapping, Sequence

from revarq.domain.models.window_index import WindowIndex
from revarq.domain.sampling.seeded_sampler import SeededSampler

__all__ = ["WindowQuotaSampler"]

_REMAINDER_LABEL = "remainder"


class WindowQuotaSampler:
    def __init__(self, sampler: SeededSampler) -> None:
        self._sampler = sampler

    def sample[T](self, by_window: Mapping[WindowIndex, Sequence[T]], total: int) -> list[T]:
        if not by_window:
            return []
        windows = sorted(by_window)
        pool = [item for window in windows for item in by_window[window]]
        sizes = {window: len(by_window[window]) for window in windows}
        chosen = self._draw_quotas(sizes, total // len(windows))
        taken = set(chosen)
        leftovers = [position for position in range(len(pool)) if position not in taken]
        extra = self._sampler.derive(_REMAINDER_LABEL).sample(leftovers, total - len(chosen))
        return [pool[position] for position in [*chosen, *extra]]

    def _draw_quotas(self, sizes: Mapping[WindowIndex, int], quota: int) -> list[int]:
        chosen: list[int] = []
        offset = 0
        for window, size in sizes.items():
            positions = list(range(offset, offset + size))
            window_sampler = self._sampler.derive(f"W{window.number}")
            chosen.extend(window_sampler.sample(positions, min(quota, size)))
            offset += size
        return chosen
