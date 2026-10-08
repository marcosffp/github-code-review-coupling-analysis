from revarq.domain.metrics.sensitivity_sets import SensitivitySet, restrict
from tests.fakes.sar_builders import sar_row


def _ids(subset: SensitivitySet) -> list[int]:
    records = [
        sar_row(1),
        sar_row(2, had_human_review=False),
        sar_row(3, author_is_bot=True),
        sar_row(4, author_is_ai_agent=True),
        sar_row(5, creates_or_removes_module=True),
        sar_row(6, creates_or_removes_module=None),
        sar_row(7, large=True),
    ]
    return [record.pr_id for record in restrict(records, subset)]


def test_each_named_set_drops_exactly_its_pull_requests() -> None:
    assert _ids(SensitivitySet.ONLY_REVIEWED) == [1, 3, 4, 5, 6, 7]
    assert _ids(SensitivitySet.NO_BOTS) == [1, 2, 4, 5, 6, 7]
    assert _ids(SensitivitySet.NO_AI_AGENTS) == [1, 2, 3, 5, 6, 7]
    assert _ids(SensitivitySet.NO_MODULE_CHANGES) == [1, 2, 3, 4, 6, 7]
    assert _ids(SensitivitySet.NO_LARGE_PRS) == [1, 2, 3, 4, 5, 6]
