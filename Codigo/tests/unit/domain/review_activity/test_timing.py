from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.review_activity.timing import merge_time_hours
from tests.fakes.builders import pull_request

_CREATED = datetime(2024, 1, 1, tzinfo=UTC)


def test_merge_time_in_hours() -> None:
    pr = pull_request(created_at=_CREATED, merged_at=_CREATED + timedelta(hours=36))

    assert merge_time_hours(pr) == 36.0


def test_ninety_minutes_is_one_and_a_half_hours() -> None:
    pr = pull_request(created_at=_CREATED, merged_at=_CREATED + timedelta(minutes=90))

    assert merge_time_hours(pr) == 1.5


def test_instant_merge_is_zero() -> None:
    pr = pull_request(created_at=_CREATED, merged_at=_CREATED)

    assert merge_time_hours(pr) == 0.0


def test_time_zones_are_taken_into_account() -> None:
    plus_three = timezone(timedelta(hours=3))
    pr = pull_request(
        created_at=_CREATED,
        merged_at=datetime(2024, 1, 1, 5, 0, tzinfo=plus_three),
    )

    assert merge_time_hours(pr) == 2.0


def test_merge_time_across_a_dst_change_counts_real_hours() -> None:
    new_york = ZoneInfo("America/New_York")
    pr = pull_request(
        created_at=datetime(2024, 11, 3, 0, 30, tzinfo=new_york),
        merged_at=datetime(2024, 11, 3, 3, 30, tzinfo=new_york),
    )

    assert merge_time_hours(pr) == 4.0


def test_unmerged_pull_request_is_rejected() -> None:
    with pytest.raises(ContractViolation, match="not merged"):
        merge_time_hours(pull_request(merged_at=None))
