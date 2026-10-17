from dataclasses import replace

import pytest

from revarq.application.stages.check_prefix import CheckPrefix
from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.records import FunnelDecisionRecord
from revarq.domain.funnel.states import Decision
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords


def _record(position: int) -> FunnelDecisionRecord:
    d = Decision.ELEGIVEL
    return FunnelDecisionRecord(
        RepoId("acme", f"r{position}"), Language.PYTHON, position, d, d, d, d, None
    )


def _stage(p1: list[int], p2: list[int], target: int) -> tuple[CheckPrefix, FakeRunLogger]:
    rows = {
        Member.P1: InMemoryRecords([_record(n) for n in p1]),
        Member.P2: InMemoryRecords([_record(n) for n in p2]),
    }
    logger = FakeRunLogger()
    return CheckPrefix((Member.P1, Member.P2), lambda m: rows[m], target, logger), logger


def test_covered_prefix_passes_and_is_logged() -> None:
    stage, logger = _stage([1, 3, 5], [2, 4, 6], target=4)

    stage.run()

    assert "prefix ends at position 4" in logger.infos[0]


def test_a_short_member_makes_the_stage_refuse() -> None:
    stage, _ = _stage([1, 3, 5], [2], target=4)

    with pytest.raises(ContractViolation, match="P2 stopped at position 2"):
        stage.run()


def test_without_funnel_decisions_there_is_nothing_to_check() -> None:
    stage, logger = _stage([], [], target=4)

    stage.run()

    assert logger.infos == []


def test_a_member_collected_under_another_configuration_makes_the_stage_refuse() -> None:
    rows = {
        Member.P1: InMemoryRecords([replace(_record(1), config_hash="aaaa")]),
        Member.P2: InMemoryRecords([replace(_record(2), config_hash="bbbb")]),
    }
    stage = CheckPrefix((Member.P1, Member.P2), lambda m: rows[m], 2, FakeRunLogger())

    with pytest.raises(ContractViolation, match="different configurations"):
        stage.run()
