import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.prefix_coverage import check_global_prefix
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId


def _record(
    position: int,
    decision: Decision = Decision.ELEGIVEL,
    *,
    database_id: int | None = None,
    attempts: int = 1,
) -> FunnelDecisionRecord:
    return FunnelDecisionRecord(
        RepoId("acme", f"r{position:03d}"),
        Language.PYTHON,
        position,
        decision,
        decision,
        decision,
        decision,
        None,
        attempts,
        database_id,
    )


def test_the_prefix_ends_at_the_target_th_approved_of_the_union() -> None:
    a = [_record(1), _record(3), _record(5)]
    b = [_record(2), _record(4, Decision.NAO_ELEGIVEL), _record(6)]

    report = check_global_prefix({"P1": a, "P2": b}, target=4)

    assert report.prefix == 5  # aprovados em 1, 2, 3, 5: o quarto está na posição 5
    assert report.covered


def test_every_member_reaching_the_prefix_covers_it() -> None:
    a = [_record(1), _record(3), _record(7)]
    b = [_record(2), _record(4), _record(8)]

    report = check_global_prefix({"P1": a, "P2": b}, target=4)

    assert report.prefix == 4
    assert report.covered
    assert report.short == {}


def test_a_member_that_stopped_before_the_prefix_is_reported() -> None:
    a = [_record(1), _record(3), _record(5)]
    b = [_record(2)]  # parou na posição 2: o que ela teria na 4 e na 6 não foi avaliado

    report = check_global_prefix({"P1": a, "P2": b}, target=4)

    assert report.prefix == 5
    assert report.short == {"P2": 2}
    assert not report.covered
    assert "P2 stopped at position 2" in report.render()


def test_fewer_approved_than_the_target_has_no_prefix() -> None:
    report = check_global_prefix({"P1": [_record(1)], "P2": [_record(2)]}, target=5)

    assert report.prefix is None
    assert not report.covered
    assert "keep collecting" in report.render()


def test_an_unresolved_candidate_ends_the_members_frontier() -> None:
    undetermined = _record(3, Decision.NAO_DETERMINADO)
    a = [_record(1), _record(2), undetermined, _record(4)]

    report = check_global_prefix({"P1": a}, target=1)

    assert report.frontiers["P1"] == 2


def test_the_same_repository_id_under_two_names_counts_once() -> None:
    a = [_record(1, database_id=99)]
    b = [_record(2, database_id=99), _record(3)]

    report = check_global_prefix({"P1": a, "P2": b}, target=2)

    assert report.duplicates_dropped == 1
    assert report.approved == 2
    assert report.prefix == 3


def test_target_must_be_positive() -> None:
    with pytest.raises(ContractViolation):
        check_global_prefix({}, target=0)


def test_a_member_that_resolved_its_whole_slice_is_covered_even_if_it_ended_early() -> None:
    a = [_record(1), _record(3), _record(5)]
    b = [_record(2)]  # a fatia de P2 só tinha 1 candidato: acabou a lista

    report = check_global_prefix({"P1": a, "P2": b}, target=4, slice_sizes={"P1": 9, "P2": 1})

    assert report.prefix == 5
    assert report.covered
    assert "whole slice resolved" in report.render()


def test_a_slice_not_fully_resolved_still_counts_as_stopped_early() -> None:
    a = [_record(1), _record(3), _record(5)]
    b = [_record(2)]

    report = check_global_prefix({"P1": a, "P2": b}, target=4, slice_sizes={"P1": 9, "P2": 4})

    assert report.short == {"P2": 2}
