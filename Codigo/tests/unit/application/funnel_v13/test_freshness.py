from datetime import UTC, datetime

import pytest

from revarq.application.funnel_v13.evidence import STUDY_END
from revarq.application.funnel_v13.freshness import EvidenceFreshness
from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.records import FunnelDecisionRecord, RawEvidenceRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from tests.fakes.in_memory_records import InMemoryRecords

_EARLY = datetime(2026, 10, 17, 12, tzinfo=UTC)
_LATE = datetime(2026, 10, 25, 12, tzinfo=UTC)
_P1, _P2 = Member("P1"), Member("P2")


def _decision(position: int) -> FunnelDecisionRecord:
    d = Decision.ELEGIVEL
    return FunnelDecisionRecord(
        RepoId("acme", f"r{position:03d}"), Language.PYTHON, position, d, d, d, d, None, 1, None
    )


def _evidence(position: int, resource: str, observed_at: datetime) -> RawEvidenceRecord:
    return RawEvidenceRecord(
        RepoId("acme", f"r{position:03d}"), resource, "scope", "hash", "v1", observed_at, "{}"
    )


def _freshness(
    evidence: dict[Member, list[RawEvidenceRecord]],
    decisions: dict[Member, list[FunnelDecisionRecord]],
    now: datetime = _LATE,
) -> EvidenceFreshness:
    return EvidenceFreshness(
        (_P1, _P2),
        lambda member: InMemoryRecords(evidence.get(member, [])),
        lambda member: InMemoryRecords(decisions.get(member, [])),
        lambda: now,
    )


def test_evidence_from_before_the_cutoff_inside_the_prefix_is_refused_naming_the_member() -> None:
    evidence = {
        _P1: [_evidence(3, "merged_pr_count", _EARLY)],
        _P2: [_evidence(4, "structure", _LATE)],
    }
    decisions = {_P1: [_decision(3)], _P2: [_decision(4)]}

    with pytest.raises(ContractViolation, match=r"P1 \(1\).*complementar.sh") as error:
        _freshness(evidence, decisions).require(prefix=10)

    assert "P2" not in str(error.value)


def test_stale_evidence_beyond_the_prefix_does_not_matter() -> None:
    evidence = {_P1: [_evidence(30, "pull_request_harvest", _EARLY)]}
    decisions = {_P1: [_decision(30)]}

    _freshness(evidence, decisions).require(prefix=10)


def test_evidence_collected_after_the_cutoff_is_fine() -> None:
    evidence = {_P1: [_evidence(3, "merged_pr_count", STUDY_END), _evidence(3, "structure", _LATE)]}

    _freshness(evidence, {_P1: [_decision(3)]}).require(prefix=10)


def test_the_repository_metadata_has_no_period_and_is_never_stale() -> None:
    evidence = {_P1: [_evidence(3, "repository_metadata", _EARLY)]}

    _freshness(evidence, {_P1: [_decision(3)]}).require(prefix=10)


def test_before_the_cutoff_nothing_is_stale_yet() -> None:
    evidence = {_P1: [_evidence(3, "merged_pr_count", _EARLY)]}
    now = datetime(2026, 10, 20, tzinfo=UTC)

    _freshness(evidence, {_P1: [_decision(3)]}, now).require(prefix=10)


def test_without_a_prefix_there_is_nothing_to_check() -> None:
    evidence = {_P1: [_evidence(3, "merged_pr_count", _EARLY)]}

    _freshness(evidence, {_P1: [_decision(3)]}).require(prefix=None)
