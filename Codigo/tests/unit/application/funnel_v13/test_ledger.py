from dataclasses import replace
from datetime import UTC, datetime

import pytest

from revarq.application.funnel_v13 import evidence_codec as codec
from revarq.application.funnel_v13.evaluator import evaluate_candidate
from revarq.application.funnel_v13.evidence import (
    STUDY_END,
    PairInputs,
    PullRequestHarvest,
    StructuralMeasures,
)
from revarq.application.funnel_v13.ledger import (
    EvidenceLedger,
    RecordingEvidence,
    recorded_structures,
    request_hash,
)
from revarq.domain.errors import ContractViolation, TransientError
from revarq.domain.funnel.records import RawEvidenceRecord
from revarq.domain.funnel.states import Decision, Rq
from revarq.domain.funnel.thresholds import FunnelV13Thresholds
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from tests.fakes.in_memory_records import InMemoryRecords

_REPO = RepoId("acme", "tiny")
_NOW = datetime(2026, 10, 24, 12, tzinfo=UTC)
_GOOD = StructuralMeasures(10, 10, 40, 100, 98, 200, 20, 6)


class _Source:
    """Conta quantas vezes cada recurso foi pedido à rede."""

    def __init__(self, *, merged: int = 100, humans: int = 90, fail_once: bool = False) -> None:
        self.calls: dict[str, int] = {}
        self._merged = merged
        self._humans = humans
        self._fail_once = fail_once

    def _hit(self, name: str) -> None:
        self.calls[name] = self.calls.get(name, 0) + 1

    def metadata(self) -> RepositoryMetadata:
        self._hit("metadata")
        return RepositoryMetadata(
            _REPO,
            "TypeScript",
            120,
            0,
            datetime(2026, 9, 1, tzinfo=UTC),
            "main",
            description="tiny",
            topics=("a", "b"),
            created_at=datetime(2020, 1, 1, tzinfo=UTC),
            primary_language_share=0.9,
        )

    def merged_pr_count(self) -> int:
        self._hit("t6")
        if self._fail_once and self.calls["t6"] == 1:
            raise TransientError("boom")
        return self._merged

    def harvest(self) -> PullRequestHarvest:
        self._hit("harvest")
        return PullRequestHarvest(self._merged, self._merged, self._humans)

    def structure(self) -> StructuralMeasures:
        self._hit("structure")
        return _GOOD


def _ledger() -> tuple[EvidenceLedger, InMemoryRecords[RawEvidenceRecord]]:
    store: InMemoryRecords[RawEvidenceRecord] = InMemoryRecords()
    return EvidenceLedger(store, store), store


def _recording(source: _Source, ledger: EvidenceLedger) -> RecordingEvidence:
    return RecordingEvidence(source, _REPO, ledger, lambda: _NOW)


def test_a_second_evaluation_is_served_entirely_from_the_ledger() -> None:
    ledger, store = _ledger()
    source = _Source()
    thresholds = FunnelV13Thresholds()

    first = evaluate_candidate(_recording(source, ledger), thresholds)
    second = evaluate_candidate(_recording(source, ledger), thresholds)

    assert source.calls == {"metadata": 1, "t6": 1, "harvest": 1, "structure": 1}
    assert first.decisions == second.decisions
    assert {row.resource for row in store.read_all()} == {
        "repository_metadata",
        "merged_pr_count",
        "pull_request_harvest",
        "structure",
    }


def test_new_thresholds_reevaluate_the_stored_evidence_without_the_network() -> None:
    ledger, _ = _ledger()
    source = _Source(merged=25, humans=25)
    strict = FunnelV13Thresholds()
    lenient = FunnelV13Thresholds(min_merged_prs=10)

    before = evaluate_candidate(_recording(source, ledger), strict)
    after = evaluate_candidate(_recording(source, ledger), lenient)

    assert before.decisions[Rq.RQ1][0] is Decision.ELEGIVEL
    assert after.decisions[Rq.RQ1][0] is Decision.ELEGIVEL
    assert source.calls["t6"] == 1  # a segunda avaliação não pediu nada à rede


def test_a_technical_failure_is_not_written_so_the_retry_asks_again() -> None:
    ledger, store = _ledger()
    source = _Source(fail_once=True)

    failed = evaluate_candidate(_recording(source, ledger), FunnelV13Thresholds())
    retried = evaluate_candidate(_recording(source, ledger), FunnelV13Thresholds())

    assert failed.decisions[Rq.RQ1][0] is Decision.NAO_DETERMINADO
    assert retried.decisions[Rq.RQ1][0] is Decision.ELEGIVEL
    assert source.calls["t6"] == 2
    assert source.calls["metadata"] == 1  # o que já foi medido não é refeito
    assert len([r for r in store.read_all() if r.resource == "merged_pr_count"]) == 1


def test_metadata_round_trips_through_the_ledger() -> None:
    ledger, _ = _ledger()
    source = _Source()

    original = _recording(source, ledger).metadata()
    restored = _recording(source, ledger).metadata()

    assert restored == original
    assert source.calls["metadata"] == 1


def test_a_structure_measurement_that_failed_is_never_recorded() -> None:
    ledger, store = _ledger()

    class _Broken(_Source):
        def structure(self) -> StructuralMeasures:
            return StructuralMeasures(
                None, None, None, None, None, None, None, None, failure="clone failed"
            )

    _recording(_Broken(), ledger).structure()

    assert store.read_all() == []


def test_a_structure_whose_snapshots_failed_is_not_recorded_either() -> None:
    ledger, store = _ledger()

    class _PairsBroken(_Source):
        def structure(self) -> StructuralMeasures:
            return StructuralMeasures(5, 5, 25, 100, 100, 50, 0, None, pair_failure="clone died")

    _recording(_PairsBroken(), ledger).structure()

    assert store.read_all() == []  # a retentativa mede de novo os 14 snapshots


def test_an_unknown_format_is_refused() -> None:
    ledger, _ = _ledger()
    row = RawEvidenceRecord(_REPO, "x", "y", "h", "v99", _NOW, "{}")

    with pytest.raises(ContractViolation, match="unsupported"):
        ledger.record(row)


def test_recorded_structures_keep_the_latest_structure_row_of_each_repository() -> None:
    scope = STUDY_END.date().isoformat()
    older = StructuralMeasures(5, 5, 25, 100, 100, 50, 0, 1)
    newer = replace(older, valid_pairs=4, pairs=PairInputs((0,) * 13, (None,) * 14))
    repo = RepoId("o", "r")

    def row(
        measures: StructuralMeasures, hour: int, resource: str = "structure"
    ) -> RawEvidenceRecord:
        return RawEvidenceRecord(
            repo,
            resource,
            scope,
            request_hash(resource, scope),
            codec.FORMAT,
            datetime(2026, 10, 24, hour, tzinfo=UTC),
            codec.encode_structure(measures),
        )

    rows = [row(newer, 10), row(older, 9), row(older, 11, "other"), row(older, 12, "metadata")]
    loaded = recorded_structures(rows)

    assert set(loaded) == {repo}
    assert loaded[repo] == newer


_EARLY = datetime(2026, 10, 17, 12, tzinfo=UTC)


def test_evidence_seen_before_the_cutoff_is_collected_again_once_the_cutoff_has_passed() -> None:
    ledger, store = _ledger()
    source = _Source()

    RecordingEvidence(source, _REPO, ledger, lambda: _EARLY).merged_pr_count()
    RecordingEvidence(source, _REPO, ledger, lambda: _EARLY).harvest()
    RecordingEvidence(source, _REPO, ledger, lambda: _EARLY).structure()
    RecordingEvidence(source, _REPO, ledger, lambda: _EARLY).metadata()
    assert source.calls == {"t6": 1, "harvest": 1, "structure": 1, "metadata": 1}

    late = RecordingEvidence(source, _REPO, ledger, lambda: _NOW)
    late.merged_pr_count()
    late.harvest()
    late.structure()
    late.metadata()

    # o que cobre a janela do estudo vence; os metadados do repositório não têm período
    assert source.calls == {"t6": 2, "harvest": 2, "structure": 2, "metadata": 1}
    refreshed = {row.resource: row.observed_at for row in store.read_all()}
    assert refreshed["merged_pr_count"] == _NOW
    assert refreshed["repository_metadata"] == _EARLY
    assert len(store.read_all()) == 4  # a observação nova troca a antiga, não a duplica


def test_evidence_seen_before_the_cutoff_is_reused_until_the_cutoff() -> None:
    ledger, _ = _ledger()
    source = _Source()
    before_cutoff = datetime(2026, 10, 20, tzinfo=UTC)

    RecordingEvidence(source, _REPO, ledger, lambda: _EARLY).merged_pr_count()
    RecordingEvidence(source, _REPO, ledger, lambda: before_cutoff).merged_pr_count()

    assert source.calls == {"t6": 1}


def test_evidence_seen_after_the_cutoff_is_final() -> None:
    ledger, _ = _ledger()
    source = _Source()

    RecordingEvidence(source, _REPO, ledger, lambda: _NOW).merged_pr_count()
    RecordingEvidence(
        source, _REPO, ledger, lambda: datetime(2027, 1, 1, tzinfo=UTC)
    ).merged_pr_count()

    assert source.calls == {"t6": 1}
