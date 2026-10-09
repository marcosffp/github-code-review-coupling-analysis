import math
from collections.abc import Sequence

import numpy
import pytest

from revarq.adapters.analysis.statsmodels_residuals import StatsmodelsResiduals
from revarq.application.residual_sar import with_residual_sar
from revarq.domain.models.pull_request_type import PullRequestType
from tests.fakes.sar_builders import sar_row


class _Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[list[float], list[list[float]], list[list[str]]]] = []

    def residuals(
        self,
        response: Sequence[float],
        numeric: Sequence[Sequence[float]],
        categorical: Sequence[Sequence[str]],
    ) -> list[float]:
        self.calls.append(
            (list(response), [list(c) for c in numeric], [list(c) for c in categorical])
        )
        return [float(i) for i in range(len(response))]


def test_the_regression_receives_the_logs_the_module_count_and_the_factors() -> None:
    rows = [
        sar_row(
            1,
            review_activity_score=0.2,
            changed_lines=0,
            changed_files=1,
            touched_module_count=2,
            pr_type=PullRequestType.FIX,
        ),
        sar_row(
            2, review_activity_score=0.8, changed_lines=9, changed_files=3, touched_module_count=1
        ),
    ]
    recorder = _Recorder()

    result = with_residual_sar(rows, recorder)

    response, numeric, categorical = recorder.calls[0]
    assert response == [0.2, 0.8]
    assert numeric[0] == [0.0, math.log(10)]
    assert numeric[1] == [math.log(2), math.log(4)]
    assert numeric[2] == [2.0, 1.0]
    assert categorical == [["fix", "feat"], ["o__r", "o__r"]]
    assert [row.sar_residual for row in result] == [0.0, 1.0]


def test_a_repository_with_one_pull_request_stays_out_of_the_fit_and_has_no_residual() -> None:
    rows = [sar_row(1), sar_row(2), sar_row(1, "x/y")]
    recorder = _Recorder()

    result = with_residual_sar(rows, recorder)

    assert len(recorder.calls[0][0]) == 2
    assert [row.sar_residual for row in result] == [0.0, 1.0, None]
    assert [row.repo_id.value for row in result] == ["o__r", "o__r", "x__y"]


def test_every_repository_with_one_pull_request_skips_the_regression() -> None:
    recorder = _Recorder()

    result = with_residual_sar([sar_row(1), sar_row(1, "x/y")], recorder)

    assert recorder.calls == []
    assert [row.sar_residual for row in result] == [None, None]


def test_the_residual_loses_the_size_effect_with_the_real_adapter() -> None:
    rng = numpy.random.default_rng(3)
    rows = []
    for index in range(60):
        lines = int(rng.integers(1, 500))
        repo = "o/a" if index % 2 else "o/b"
        sar = min(
            1.0,
            max(
                0.0, 0.1 * math.log1p(lines) + (0.2 if repo == "o/a" else 0.0) + rng.normal(0, 0.01)
            ),
        )
        rows.append(
            sar_row(
                index,
                repo,
                changed_lines=lines,
                changed_files=1 + lines // 50,
                review_activity_score=sar,
            )
        )

    result = with_residual_sar(rows, StatsmodelsResiduals())

    residual = [r.sar_residual for r in result]
    assert None not in residual
    log_lines = [math.log1p(r.changed_lines) for r in result]
    assert abs(numpy.corrcoef(residual, log_lines)[0, 1]) < 1e-9  # type: ignore[arg-type]
    assert abs(numpy.mean(residual)) < 1e-9  # type: ignore[arg-type]
    assert residual[0] == pytest.approx(residual[0])
