from datetime import UTC, datetime, timedelta

import pytest

from revarq.application.funnel_v13.evidence import PullRequestHarvest, StructuralMeasures
from revarq.application.funnel_v13.instrumented import InstrumentedEvidence
from revarq.domain.errors import TransientError
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.ports.request_activity import ActivitySnapshot
from tests.fakes.fake_clock import FakeClock


class _Activity:
    def __init__(self) -> None:
        self.state = ActivitySnapshot()

    def snapshot(self) -> ActivitySnapshot:
        return self.state

    def spend(self, graphql: int = 0, wait: float = 0.0) -> None:
        self.state = ActivitySnapshot(
            self.state.graphql_requests + graphql,
            self.state.rest_requests,
            self.state.search_requests,
            self.state.rate_limit_wait_seconds + wait,
        )


class _Inner:
    def __init__(self, clock: FakeClock, activity: _Activity) -> None:
        self._clock = clock
        self._activity = activity
        self.fail = False

    def metadata(self) -> RepositoryMetadata:
        raise NotImplementedError

    def merged_pr_count(self) -> int:
        self._clock.advance(2)
        self._activity.spend(graphql=3, wait=1.5)
        if self.fail:
            raise TransientError("boom")
        return 40

    def harvest(self) -> PullRequestHarvest:
        raise NotImplementedError

    def structure(self) -> StructuralMeasures:
        raise NotImplementedError


def _setup() -> tuple[InstrumentedEvidence, _Inner, FakeClock]:
    clock = FakeClock(datetime(2026, 10, 24, tzinfo=UTC))
    activity = _Activity()
    inner = _Inner(clock, activity)
    cpu = iter([10.0, 10.25, 10.25, 10.5])
    return InstrumentedEvidence(inner, activity, clock.now, lambda: next(cpu)), inner, clock


def test_a_stage_records_time_cpu_requests_and_rate_limit_wait() -> None:
    evidence, _, _ = _setup()

    assert evidence.merged_pr_count() == 40

    cost = evidence.costs["t6"]
    assert cost.seconds == 2.0
    assert cost.graphql_requests == 3
    assert cost.rate_limit_wait_seconds == 1.5
    assert cost.cpu_seconds == pytest.approx(0.25)


def test_a_stage_that_fails_is_still_measured_and_the_error_goes_on() -> None:
    evidence, inner, _ = _setup()
    inner.fail = True

    with pytest.raises(TransientError):
        evidence.merged_pr_count()

    assert evidence.costs["t6"].graphql_requests == 3


def test_asking_for_the_same_stage_again_adds_the_cost_instead_of_replacing_it() -> None:
    evidence, _, _ = _setup()

    evidence.merged_pr_count()
    evidence.merged_pr_count()

    cost = evidence.costs["t6"]
    assert cost.graphql_requests == 6
    assert cost.finished_at - cost.started_at == timedelta(seconds=4)


def test_the_joined_duration_ignores_the_time_between_the_two_calls() -> None:
    evidence, _, clock = _setup()

    evidence.merged_pr_count()  # 2 s
    clock.advance(500)  # o funil fez outra etapa entre as duas consultas
    evidence.merged_pr_count()  # 2 s

    assert evidence.costs["t6"].seconds == 4.0
