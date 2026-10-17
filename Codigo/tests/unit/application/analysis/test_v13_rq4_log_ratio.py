import math
from types import SimpleNamespace
from typing import Any

import pytest

from revarq.application.analysis.v13_rq4 import _log_ratio_fit, _Pair
from revarq.domain.study.structure import relative_growth


class _Stats:
    def __init__(self) -> None:
        self.calls: list[tuple[list[float], list[str]]] = []

    def fit_mixed(self, response: Any, predictors: Any, groups: Any) -> str:
        self.calls.append((list(response), list(groups)))
        return "fit"


def _pair(repo: str, window: int, before: int, after: int) -> _Pair:
    growth = relative_growth(before, after)
    assert growth is not None
    return _Pair(repo, "python", window, 0.1, growth, before, 12)


def test_pairs_whose_edges_collapse_to_zero_leave_only_the_log_ratio_sensitivity() -> None:
    stats = _Stats()
    context: Any = SimpleNamespace(stats=stats)
    pairs = [_pair("o/a", 1, 10, 20), _pair("o/a", 2, 10, 0), _pair("o/b", 1, 8, 4)]

    fit: Any = _log_ratio_fit(context, pairs)  # g = -1 não derruba a análise
    assert fit == "fit"

    ((response, groups),) = stats.calls
    assert response == pytest.approx([math.log(2), math.log(0.5)])  # log(E_{k+1}/E_k)
    assert groups == ["o/a", "o/b"]
