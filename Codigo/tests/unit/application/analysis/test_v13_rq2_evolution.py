from types import SimpleNamespace
from typing import Any, cast

from revarq.application.analysis.context import AnalysisContext
from revarq.application.analysis.v13_rq2 import _evolution
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.study_metrics_records import RepositoryWindowRecord
from revarq.domain.models.study_v13_input import StudyV13Input


def _rows(owner: str, *, eligible: bool, start: int | None) -> list[RepositoryWindowRecord]:
    repo = RepoId(owner, "r")
    return [
        RepositoryWindowRecord(
            repo, Language.PYTHON, k, 5, 3, 0.5, eligible, edges=10 + k, edges_start=start
        )
        for k in range(1, 14)
    ]


def test_the_trend_uses_s0_to_s13_and_only_rq4_eligible_repositories() -> None:
    seen: list[list[float | None]] = []

    def trend(values: list[float | None]) -> Any:
        seen.append(values)
        return SimpleNamespace(tau=0.5, p_value=0.01)

    context = cast(AnalysisContext, SimpleNamespace(stats=SimpleNamespace(trend=trend)))
    windows = (*_rows("a", eligible=True, start=9), *_rows("b", eligible=False, start=9))
    data = StudyV13Input((), windows, ())

    table = _evolution(context, data)

    assert [row[0] for row in table] == ["a__r"]
    assert len(seen) == 1
    assert len(seen[0]) == 14  # S_0 a S_13
    assert seen[0][0] == 9.0
