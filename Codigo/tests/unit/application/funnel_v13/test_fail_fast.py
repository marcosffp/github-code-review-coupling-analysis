import pytest

from revarq.application.funnel_v13.evidence import PullRequestHarvest, StructuralMeasures
from revarq.application.funnel_v13.fail_fast import FailFastGuard, FailFastLimits, error_class
from revarq.application.funnel_v13.guarded import DiscardGuardEvidence
from revarq.domain.errors import ContractViolation, FailFastAbort, PermanentError
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.ports.request_activity import ActivitySnapshot


def test_the_same_defect_in_different_repositories_is_one_class() -> None:
    first = error_class("PermanentError", "acme/tiny: Expected NAME at 83203")
    second = error_class("PermanentError", "other__repo:  expected name at 9")

    assert first == second
    assert error_class("TransientError", "Expected NAME at 1") != first


def test_five_failures_of_the_same_class_in_a_row_abort() -> None:
    guard = FailFastGuard()
    for _ in range(4):
        guard.observe("PermanentError: expected name")

    with pytest.raises(FailFastAbort, match="same error"):
        guard.observe("PermanentError: expected name")


def test_a_success_or_another_class_breaks_the_streak() -> None:
    guard = FailFastGuard()
    for item in ["a", "a", "a", "a", None, "a", "a", "a", "a", None, "b"]:
        guard.observe(item)  # nunca cinco iguais seguidas


def test_ten_failures_in_the_last_fifty_abort_even_with_different_classes() -> None:
    guard = FailFastGuard()
    classes = [f"class-{n % 3}" for n in range(9)]
    for index, failure in enumerate(classes):
        guard.observe(failure)
        guard.observe(None)
        assert index < 9

    with pytest.raises(FailFastAbort, match="10 technical failures"):
        guard.observe("class-9")


def test_old_failures_leave_the_window() -> None:
    guard = FailFastGuard()
    for n in range(9):
        guard.observe(f"c{n % 2}")
        guard.observe(None)
    for _ in range(50):
        guard.observe(None)
    guard.observe("late")  # as 9 antigas já saíram das últimas 50


def test_more_than_five_percent_discarded_fails_the_unit() -> None:
    guard = FailFastGuard()
    guard.check_discards("acme__tiny", kept=95, discarded=5)  # 5% exatos passam

    with pytest.raises(PermanentError, match="6 of 100"):
        guard.check_discards("acme__tiny", kept=94, discarded=6)


def test_input_without_output_and_without_discards_is_a_failure() -> None:
    guard = FailFastGuard()
    for _ in range(4):
        guard.check_discards("a__b", kept=0, discarded=0)

    with pytest.raises(FailFastAbort, match="returned nothing"):
        guard.check_discards("a__b", kept=0, discarded=0)


def test_empty_collections_are_fine_once_something_was_kept() -> None:
    guard = FailFastGuard()
    guard.check_discards("a__b", kept=30, discarded=0)
    for _ in range(10):
        guard.check_discards("a__b", kept=0, discarded=0)


def test_limits_are_validated() -> None:
    with pytest.raises(ContractViolation):
        FailFastLimits(window=5, failures_in_window=10)
    with pytest.raises(ContractViolation):
        FailFastLimits(max_discard_ratio=2)


class _Activity:
    def __init__(self) -> None:
        self.discarded = 0

    def snapshot(self) -> ActivitySnapshot:
        return ActivitySnapshot(discarded=self.discarded)


class _Inner:
    def __init__(self, activity: _Activity, kept: int, dropped: int) -> None:
        self._activity = activity
        self._kept = kept
        self._dropped = dropped

    def metadata(self) -> RepositoryMetadata:
        raise NotImplementedError

    def merged_pr_count(self) -> int:
        raise NotImplementedError

    def harvest(self) -> PullRequestHarvest:
        self._activity.discarded += self._dropped
        return PullRequestHarvest(self._kept, self._kept, self._kept)

    def structure(self) -> StructuralMeasures:
        raise NotImplementedError


def test_the_discard_guard_counts_only_the_discards_of_that_collection() -> None:
    activity = _Activity()
    activity.discarded = 40  # de candidatos anteriores nesta thread
    ok = DiscardGuardEvidence(_Inner(activity, 99, 1), RepoId("a", "b"), activity, FailFastGuard())
    bad = DiscardGuardEvidence(
        _Inner(activity, 90, 10), RepoId("a", "b"), activity, FailFastGuard()
    )

    harvest = ok.harvest()
    assert harvest.total == 100  # o descartado entra no denominador do A3
    assert harvest.readable == 99  # e fica fora do numerador
    with pytest.raises(PermanentError, match="10 of 100"):
        bad.harvest()
