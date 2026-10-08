import pytest

from revarq.adapters.progress.record_progress_store import RecordProgressStore
from revarq.application.selection.draw import DrawRepositories, draw_repositories
from revarq.application.stage_options import StageOptions
from revarq.domain.errors import ContractViolation
from revarq.domain.models.candidate_record import CandidateRecord
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.progress_record import ProgressRecord
from revarq.domain.models.progress_status import ProgressStatus
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.sampling.seeded_sampler import SeededSampler
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_run_logger import FakeRunLogger
from tests.fakes.in_memory_records import InMemoryRecords

_STARTERS = 20
_RESERVES = 4
_POOL = 30
# Com duas linguagens, P1 e P2 ficam sem repositórios.
_DRAWING_MEMBERS = (Member.P3, Member.P4, Member.P5, Member.P6)


def _candidate(language: Language, number: int, accepted: bool = True) -> CandidateRecord:
    return CandidateRecord(
        repo_id=RepoId(language.value, f"repo-{number:03d}"),
        language=language,
        accepted=accepted,
        failed_criterion=None if accepted else "C3",
        stable_release_count=6 + number if accepted else None,
        merged_pr_total=1000 + number,
        reviewed_pr_ratio=0.9 if accepted else None,
        bot_pr_ratio=0.1 if accepted else None,
    )


def _candidates(pool: int = _POOL) -> list[CandidateRecord]:
    return [_candidate(language, number) for language in Language for number in range(pool)]


def _draw(candidates: list[CandidateRecord], seed: int = 42) -> tuple[RepositoryRecord, ...]:
    return draw_repositories(candidates, SeededSampler(seed), _STARTERS, _RESERVES)


def test_draw_is_deterministic_and_independent_of_the_input_order() -> None:
    candidates = _candidates()

    first = _draw(candidates)
    second = _draw(list(reversed(candidates)))

    assert first == second


def test_a_different_seed_gives_a_different_draw() -> None:
    assert _draw(_candidates(), seed=1) != _draw(_candidates(), seed=2)


def test_each_language_gets_twenty_starters_and_four_reserves() -> None:
    drawn = _draw(_candidates())

    for language in Language:
        records = [record for record in drawn if record.language is language]
        statuses = [record.status for record in records]
        assert statuses == [RepositoryStatus.STARTER] * 20 + [RepositoryStatus.RESERVE] * 4
        assert len({record.repo_id for record in records}) == 24


def test_odd_positions_go_to_the_first_member_and_even_to_the_second() -> None:
    drawn = _draw(_candidates())
    pairs = {
        Language.TYPESCRIPT: (Member.P3, Member.P4),
        Language.PYTHON: (Member.P5, Member.P6),
    }

    for language, (first, second) in pairs.items():
        members = [record.member for record in drawn if record.language is language]
        assert members == [first, second] * 12


def test_draw_positions_run_from_one_to_twenty_four_per_language() -> None:
    drawn = _draw(_candidates())

    for language in Language:
        positions = [r.draw_position for r in drawn if r.language is language]
        assert positions == list(range(1, 25))
    for index, member in enumerate(_DRAWING_MEMBERS):
        first = 1 if index % 2 == 0 else 2
        mine = [r.draw_position for r in drawn if r.member is member]
        assert mine == list(range(first, 25, 2))


def test_every_drawing_member_gets_ten_starters_and_two_reserves() -> None:
    drawn = _draw(_candidates())

    for member in _DRAWING_MEMBERS:
        mine = [record for record in drawn if record.member is member]
        assert sum(r.status is RepositoryStatus.STARTER for r in mine) == 10
        assert sum(r.status is RepositoryStatus.RESERVE for r in mine) == 2


def test_records_carry_the_candidate_metrics_and_no_module_count() -> None:
    candidates = _candidates()
    by_id = {candidate.repo_id: candidate for candidate in candidates}

    for record in _draw(candidates):
        source = by_id[record.repo_id]
        assert record.stable_release_count == source.stable_release_count
        assert record.merged_pr_total == source.merged_pr_total
        assert record.reviewed_pr_ratio == source.reviewed_pr_ratio
        assert record.bot_pr_ratio == source.bot_pr_ratio
        assert record.module_count is None
        assert record.failed_criteria == ()


def test_rejected_candidates_are_never_drawn() -> None:
    candidates = [*_candidates(pool=24), _candidate(Language.PYTHON, 99, accepted=False)]

    drawn = _draw(candidates)

    assert RepoId("python", "repo-099") not in {record.repo_id for record in drawn}


def test_too_few_approved_candidates_fail_with_the_counts() -> None:
    candidates = _candidates(pool=24)
    candidates.remove(_candidate(Language.TYPESCRIPT, 0))

    with pytest.raises(ContractViolation, match=r"typescript.*23.*24"):
        _draw(candidates)


def test_a_language_without_candidates_fails_too() -> None:
    candidates = [c for c in _candidates() if c.language is not Language.PYTHON]

    with pytest.raises(ContractViolation, match=r"python.*0.*24"):
        _draw(candidates)


class _Harness:
    def __init__(self, candidates: list[CandidateRecord]) -> None:
        self.candidates = candidates
        self.reader = InMemoryRecords(candidates)
        self.writers = {member: InMemoryRecords[RepositoryRecord]() for member in Member}
        progress_records: InMemoryRecords[ProgressRecord] = InMemoryRecords()
        self.progress = RecordProgressStore(progress_records, progress_records, FakeClock())
        self.logger = FakeRunLogger()
        self.stage = DrawRepositories(
            reader=self.reader,
            writers=self.writers,
            sampler=SeededSampler(7),
            progress=self.progress,
            logger=self.logger,
            starters=_STARTERS,
            reserves=_RESERVES,
        )

    def current(self) -> frozenset[RepoId]:
        return frozenset(candidate.repo_id for candidate in self.candidates)

    def drawn(self) -> list[RepositoryRecord]:
        return [record for writer in self.writers.values() for record in writer.read_all()]


def test_stage_names_are_public() -> None:
    assert (DrawRepositories.STAGE, DrawRepositories.UNIT) == ("draw-repositories", "sorteio")


def test_stage_writes_each_member_file_with_their_share() -> None:
    harness = _Harness(_candidates())

    summary = harness.stage.run(StageOptions(), harness.current())

    assert summary.completed == ("sorteio",)
    shares = {member: len(writer.read_all()) for member, writer in harness.writers.items()}
    assert shares == {
        Member.P1: 0,
        Member.P2: 0,
        Member.P3: 12,
        Member.P4: 12,
        Member.P5: 12,
        Member.P6: 12,
    }
    assert harness.progress.status_of("draw-repositories", "sorteio") is ProgressStatus.OK


def test_stage_is_checkpointed_and_force_draws_again() -> None:
    harness = _Harness(_candidates())
    harness.stage.run(StageOptions(), harness.current())
    harness.writers[Member.P3].overwrite([_stale_record()])

    skipped = harness.stage.run(StageOptions(), harness.current())
    forced = harness.stage.run(StageOptions(force=True), harness.current())

    assert skipped.skipped == ("sorteio",)
    assert forced.completed == ("sorteio",)
    assert len(harness.writers[Member.P3].read_all()) == 12
    assert all(r.status is not RepositoryStatus.REJECTED for r in harness.drawn())


def _stale_record() -> RepositoryRecord:
    return RepositoryRecord(
        RepoId("old", "repo"), Member.P3, Language.TYPESCRIPT, RepositoryStatus.REJECTED
    )


def test_stage_ignores_candidates_outside_the_current_search() -> None:
    old = [_candidate(language, 500 + n) for language in Language for n in range(5)]
    harness = _Harness([*_candidates(), *old])
    current = frozenset(candidate.repo_id for candidate in _candidates())

    harness.stage.run(StageOptions(), current)

    assert {record.repo_id for record in harness.drawn()} <= current
    assert len(harness.drawn()) == 48


def test_stale_candidates_do_not_make_up_for_missing_current_ones() -> None:
    old = [_candidate(language, 500 + n) for language in Language for n in range(5)]
    harness = _Harness([*_candidates(pool=23), *old])
    current = frozenset(candidate.repo_id for candidate in _candidates(pool=23))

    with pytest.raises(ContractViolation, match="23"):
        harness.stage.run(StageOptions(), current)

    assert harness.drawn() == []


def test_stage_logs_the_drawn_order_per_language() -> None:
    harness = _Harness(_candidates())

    harness.stage.run(StageOptions(), harness.current())

    assert len(harness.logger.infos) == len(Language)
    for language, message in zip(Language, harness.logger.infos, strict=True):
        expected = draw_repositories(harness.candidates, SeededSampler(7), _STARTERS, _RESERVES)
        order = [str(r.repo_id) for r in expected if r.language is language]
        assert message.startswith(f"draw {language.value}: ")
        positions = message.split(": ", 1)[1].split(", ")
        assert [item.split(" ")[1] for item in positions] == order
        assert positions[0].startswith("1 ")
        assert positions[-1].startswith("24 ")
        assert len(order) == 24


def test_stage_does_not_write_or_log_when_a_language_lacks_candidates() -> None:
    harness = _Harness(_candidates(pool=23))

    with pytest.raises(ContractViolation):
        harness.stage.run(StageOptions(), harness.current())

    assert harness.drawn() == []
    assert harness.logger.infos == []
