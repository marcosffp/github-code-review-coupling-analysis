from datetime import UTC, datetime

from revarq.application.funnel_v13.evaluator import evaluate_candidate
from revarq.application.funnel_v13.evidence import PullRequestHarvest, StructuralMeasures
from revarq.application.funnel_v13.ledger import EvidenceLedger, RecordingEvidence
from revarq.application.funnel_v13.writes import put
from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.funnel.records import RawEvidenceRecord
from revarq.domain.funnel.states import CriterionState, Decision, Rq
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from tests.fakes.in_memory_records import InMemoryRecords

T = FunnelV13Thresholds()
_REPO = RepoId("acme", "tiny")
_GOOD = StructuralMeasures(10, 10, 40, 100, 98, 200, 20, 6)


class _Source:
    def __init__(
        self,
        harvest: PullRequestHarvest | Exception | None = None,
        metadata_error: Exception | None = None,
    ) -> None:
        self._harvest = harvest if harvest is not None else PullRequestHarvest(100, 100, 90)
        self._metadata_error = metadata_error

    def metadata(self) -> RepositoryMetadata:
        if self._metadata_error is not None:
            raise self._metadata_error
        return RepositoryMetadata(
            _REPO,
            "Python",
            120,
            0,
            datetime(2026, 9, 1, tzinfo=UTC),
            "main",
            created_at=datetime(2020, 1, 1, tzinfo=UTC),
        )

    def merged_pr_count(self) -> int:
        return 100

    def harvest(self) -> PullRequestHarvest:
        if isinstance(self._harvest, Exception):
            raise self._harvest
        return self._harvest

    def structure(self) -> StructuralMeasures:
        return _GOOD


def test_a_data_error_of_one_repository_is_a_failure_not_an_abort() -> None:
    verdict = evaluate_candidate(_Source(metadata_error=ContractViolation("bad stars")), T)

    assert verdict.decisions[Rq.RQ1] == (Decision.NAO_DETERMINADO, None)
    failure = verdict.outcomes[Rq.RQ1]["T1"]
    assert failure.state is CriterionState.FALHA
    assert "data failure" in failure.detail


def test_a_permanent_error_in_the_collection_is_a_failure_never_a_rejection() -> None:
    verdict = evaluate_candidate(_Source(PermanentError("12 of 100 discarded")), T)

    assert verdict.decisions[Rq.RQ1][0] is Decision.NAO_DETERMINADO
    assert verdict.outcomes[Rq.RQ1]["A1"].state is CriterionState.FALHA
    assert "permanent failure" in verdict.outcomes[Rq.RQ1]["A1"].detail


def test_a_collection_that_returned_nothing_after_t6_is_indeterminate_not_rejected() -> None:
    verdict = evaluate_candidate(_Source(PullRequestHarvest(0, 0, 0)), T)

    assert verdict.decisions[Rq.RQ1][0] is Decision.INDETERMINADO
    assert verdict.outcomes[Rq.RQ1]["A1"].state is CriterionState.INDETERMINADO
    assert verdict.outcomes[Rq.RQ1]["A3"].state is CriterionState.INDETERMINADO


def test_the_stored_collection_is_not_reused_when_the_bots_list_changes() -> None:
    store: InMemoryRecords[RawEvidenceRecord] = InMemoryRecords()
    ledger = EvidenceLedger(store, store)
    now = datetime(2026, 10, 24, tzinfo=UTC)

    def evidence(harvest: PullRequestHarvest, digest: str) -> RecordingEvidence:
        return RecordingEvidence(_Source(harvest), _REPO, ledger, lambda: now, bots_digest=digest)

    first = evidence(PullRequestHarvest(100, 100, 90), "aaaaaaaaaaaa1111")
    second = evidence(PullRequestHarvest(100, 100, 40), "bbbbbbbbbbbb2222")

    assert first.harvest().human_authored == 90
    assert second.harvest().human_authored == 40  # outra lista de bots, outra contagem
    assert first.harvest().human_authored == 90  # a mesma lista reaproveita o livro
    assert len([r for r in store.read_all() if r.resource == "pull_request_harvest"]) == 2


class _Upserting:
    def __init__(self) -> None:
        self.upserted: list[object] = []

    def upsert(self, records: object) -> None:
        self.upserted.append(records)

    def replace_matching(self, predicate: object, records: object) -> None:
        raise AssertionError("must not scan the table when upsert exists")


def test_put_uses_upsert_when_the_writer_has_it_and_replace_matching_otherwise() -> None:
    upserting = _Upserting()
    put(upserting, [1], lambda _item: True)  # type: ignore[arg-type]
    assert upserting.upserted == [[1]]

    store: InMemoryRecords[int] = InMemoryRecords()
    put(store, [1, 2], lambda _item: True)
    put(store, [3], lambda item: item == 1)
    assert sorted(store.read_all()) == [2, 3]


def test_a_snapshot_without_production_files_is_indeterminate_for_s1_and_s2() -> None:
    class _Empty(_Source):
        def structure(self) -> StructuralMeasures:
            return StructuralMeasures(0, 0, 0, 0, 0, 0, 0, None)

    verdict = evaluate_candidate(_Empty(), T)

    assert verdict.decisions[Rq.RQ1][0] is Decision.ELEGIVEL
    for rq in (Rq.RQ2, Rq.RQ3, Rq.RQ4):
        assert verdict.outcomes[rq]["S1"].state is CriterionState.INDETERMINADO
        assert verdict.outcomes[rq]["S2"].state is CriterionState.INDETERMINADO
        assert verdict.decisions[rq][0] is Decision.INDETERMINADO


def test_a_failed_structure_measurement_carries_its_reason_into_the_criteria() -> None:
    class _Broken(_Source):
        def structure(self) -> StructuralMeasures:
            return StructuralMeasures(
                None, None, None, None, None, None, None, None, failure="npx exited with code 1"
            )

    verdict = evaluate_candidate(_Broken(), T)

    for rq in (Rq.RQ2, Rq.RQ3, Rq.RQ4):
        assert verdict.outcomes[rq]["S2"].state is CriterionState.FALHA
        assert "npx exited with code 1" in verdict.outcomes[rq]["S2"].detail
        assert "npx exited with code 1" in verdict.outcomes[rq]["S1"].detail
    assert "npx exited with code 1" in verdict.outcomes[Rq.RQ4]["A2"].detail


def test_t5_uses_the_push_date_of_the_repository_when_it_is_known() -> None:
    class _Pushed(_Source):
        def metadata(self) -> RepositoryMetadata:
            return RepositoryMetadata(
                _REPO,
                "Python",
                120,
                0,
                datetime(2023, 1, 1, tzinfo=UTC),  # a branch padrão parou antes do período
                "main",
                pushed_at=datetime(2025, 5, 1, tzinfo=UTC),  # mas o repositório recebeu push depois
            )

    verdict = evaluate_candidate(_Pushed(), T)

    assert verdict.outcomes[Rq.RQ1]["T5"].state is CriterionState.PASSA


def test_the_verdict_carries_the_numeric_id_for_the_deduplication() -> None:
    class _WithId(_Source):
        def metadata(self) -> RepositoryMetadata:
            return RepositoryMetadata(
                _REPO, "Python", 120, 0, datetime(2026, 9, 1, tzinfo=UTC), "main", database_id=77
            )

    assert evaluate_candidate(_WithId(), T).database_id == 77
    assert evaluate_candidate(_Source(), T).database_id is None


def test_the_assessment_feeds_s1_with_modules_that_have_a_defined_instability() -> None:
    from revarq.application.funnel_v13.evidence import structural_from_assessment  # noqa: PLC0415
    from revarq.domain.models.language import Language  # noqa: PLC0415
    from revarq.domain.models.structure_measures import StructureAssessment  # noqa: PLC0415
    from tests.fakes.structure_builders import structure_measures  # noqa: PLC0415

    measures = structure_measures(
        Language.PYTHON,
        module_count=10,
        production_files=100,
        largest_module_files=30,
        unparsed_files=4,
        modules_with_cross_edge=6,
    )

    result = structural_from_assessment(StructureAssessment(measures))

    assert result.modules == 10
    assert result.modules_with_instability == 6  # só 6 módulos têm Ca + Ce > 0
    assert result.parsed_files == 96  # 4 dos 100 arquivos não foram lidos


def test_unresolved_imports_feed_s2_for_both_languages() -> None:
    from revarq.application.funnel_v13.evidence import structural_from_assessment  # noqa: PLC0415
    from revarq.domain.models.language import Language  # noqa: PLC0415
    from revarq.domain.models.structure_measures import StructureAssessment  # noqa: PLC0415
    from tests.fakes.structure_builders import structure_measures  # noqa: PLC0415

    for language in (Language.PYTHON, Language.TYPESCRIPT):
        measures = structure_measures(language, unresolved_imports=7)

        result = structural_from_assessment(StructureAssessment(measures))

        assert result.unresolved_edges == 7
