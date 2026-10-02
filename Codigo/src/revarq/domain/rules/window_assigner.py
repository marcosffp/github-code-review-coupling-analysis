"""Janelas ``Ww = (R(w-1), R(w)]`` e atribuição de datas a elas."""

from bisect import bisect_left
from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import pairwise

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.timestamps import require_aware
from revarq.domain.models.window_index import WindowIndex

__all__ = ["WindowAssigner"]

_MIN_RELEASES = 2


class WindowAssigner:
    def __init__(self, releases: Sequence[ReleaseRecord]) -> None:
        _require_valid(releases)
        self._dates = tuple(release.release_date.astimezone(UTC) for release in releases)

    @property
    def windows(self) -> tuple[WindowIndex, ...]:
        return tuple(WindowIndex(number) for number in range(1, len(self._dates)))

    def bounds(self, window: WindowIndex) -> tuple[datetime, datetime]:
        if window.number >= len(self._dates):
            raise ContractViolation(f"unknown window: {window}")
        return self._dates[window.number - 1], self._dates[window.number]

    def window_of(self, moment: datetime) -> WindowIndex | None:
        require_aware(moment, "moment")
        position = bisect_left(self._dates, moment.astimezone(UTC))
        if position == 0 or position == len(self._dates):
            return None
        return WindowIndex(position)


def _require_valid(releases: Sequence[ReleaseRecord]) -> None:
    if len(releases) < _MIN_RELEASES:
        raise ContractViolation(f"at least {_MIN_RELEASES} releases are required")
    if len({release.repo_id for release in releases}) != 1:
        raise ContractViolation("releases must belong to a single repository")
    positions = [release.release_index.position for release in releases]
    if positions != list(range(len(releases))):
        raise ContractViolation("release indexes must be contiguous from R0 in order")
    dates = [release.release_date for release in releases]
    if any(later <= earlier for earlier, later in pairwise(dates)):
        raise ContractViolation("release dates must be strictly increasing")
