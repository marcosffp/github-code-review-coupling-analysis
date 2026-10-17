from datetime import UTC, datetime, timedelta

import pytest

from revarq.config.study_config import StudyConfig
from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.rules.snapshot_plan import CalendarSnapshotPlan
from revarq.domain.study.calendar import STUDY_CALENDAR as CAL


def test_there_are_fifteen_snapshots_s0_to_s13_and_the_final_one() -> None:
    plan = CalendarSnapshotPlan()

    assert plan.windows() == tuple(range(1, 16))
    assert plan.index_of(1) == 0
    assert plan.index_of(15) == 14


def test_each_snapshot_is_one_second_before_t_k_so_the_commit_is_strictly_earlier() -> None:
    plan = CalendarSnapshotPlan()

    assert plan.snapshot_moment(1) == datetime(2023, 6, 30, 23, 59, 59, tzinfo=UTC)
    assert plan.snapshot_moment(2) == CAL.snapshot_moment(1) - timedelta(seconds=1)
    assert plan.snapshot_moment(15) == datetime(2026, 10, 23, 23, 59, 59, tzinfo=UTC)


@pytest.mark.parametrize("window", [0, 16, True])
def test_an_unknown_window_is_refused(window: int) -> None:
    with pytest.raises(ContractViolation):
        CalendarSnapshotPlan().snapshot_moment(window)


def test_the_study_config_chooses_between_the_legacy_grid_and_the_calendar() -> None:
    assert StudyConfig().configured_snapshot_plan() is None  # sem window_end e sem calendário
    calendar = StudyConfig(snapshot_grid="calendar")
    assert isinstance(calendar.snapshot_plan(), CalendarSnapshotPlan)
    assert isinstance(calendar.configured_snapshot_plan(), CalendarSnapshotPlan)
    with pytest.raises(ConfigurationError, match="snapshot_grid"):
        StudyConfig(snapshot_grid="weekly")
