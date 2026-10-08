from revarq.domain.models.diff_local_record import DiffLocalRecord
from revarq.domain.models.language import Language
from revarq.domain.rules.merge_method import MergeMethod
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.diff_local_gate import DiffLocalGate
from revarq.domain.validation.diff_local_summary import language_summaries, repository_summaries
from tests.fakes.diff_local_builders import diff_local_row, failed_diff_local_row


def _dataset(*rows: DiffLocalRecord) -> ContractDataset:
    return ContractDataset(
        repositories=(),
        releases=(),
        pull_requests=(),
        edges=(),
        couplings=(),
        deltas=(),
        diff_local=rows,
    )


def _check(*rows: DiffLocalRecord, minimum: float = 0.95) -> list[tuple[str, str, str]]:
    return [
        (violation.file, violation.key, violation.message)
        for violation in DiffLocalGate(minimum).check(_dataset(*rows))
    ]


def _partial(pr_id: int, full_name: str = "o/r", **overrides: object) -> DiffLocalRecord:
    """Concordância 0,5: 3 arestas de cada lado, 1 só de cada."""
    fields = {
        "local_edges": 3,
        "full_edges": 3,
        "only_local": 1,
        "only_full": 1,
        "agreement": 0.5,
        **overrides,
    }
    return diff_local_row(pr_id, full_name, **fields)


def test_the_gate_passes_without_a_csv_and_with_total_agreement() -> None:
    assert _check() == []
    assert _check(diff_local_row(1), diff_local_row(2)) == []


def test_the_mean_agreement_of_a_language_below_the_minimum_fails() -> None:
    found = _check(diff_local_row(1), _partial(2), _partial(3))

    assert len(found) == 1
    file, key, message = found[0]
    assert (file, key) == ("diff_local.csv", "python")
    assert "0.667" in message
    assert "0.95" in message


def test_the_mean_at_exactly_the_minimum_passes() -> None:
    rows = [diff_local_row(number) for number in range(1, 20)] + [
        diff_local_row(20, agreement=0.0, local_edges=1, only_local=1, full_edges=1, only_full=1)
    ]

    assert _check(*rows) == []


def test_each_language_is_judged_on_its_own() -> None:
    typescript = Language.TYPESCRIPT
    rows = (
        diff_local_row(1),
        _partial(2, "o/web", language=typescript),
    )

    found = _check(*rows)

    assert [key for _, key, _ in found] == ["typescript"]


def test_a_change_outside_the_diff_fails_even_with_total_agreement() -> None:
    found = _check(diff_local_row(1, outside_diff_edges=2), diff_local_row(2))

    assert [(file, key) for file, key, _ in found] == [("diff_local.csv", "o__r#1")]
    assert "2" in found[0][2]


def test_failed_rows_do_not_enter_the_mean_but_a_language_with_only_failures_is_reported() -> None:
    assert _check(diff_local_row(1), failed_diff_local_row(2)) == []

    found = _check(failed_diff_local_row(1))

    assert [key for _, key, _ in found] == ["python"]
    assert "no pull request" in found[0][2]


def test_a_repository_with_a_diff_list_that_differs_too_often_fails_g2() -> None:
    rows = [diff_local_row(number, file_list_matches=True) for number in range(1, 9)]
    rows += [diff_local_row(number, file_list_matches=False) for number in (9, 10, 11)]

    found = _check(*rows)

    assert [(file, key) for file, key, _ in found] == [("diff_local.csv", "o__r")]
    assert "8/11" in found[0][2]


def test_a_repository_at_exactly_ninety_percent_passes_g2() -> None:
    rows = [diff_local_row(number) for number in range(1, 10)]
    rows.append(diff_local_row(10, file_list_matches=False))

    assert _check(*rows) == []


def test_violations_are_sorted_by_key() -> None:
    rows = (
        diff_local_row(2, outside_diff_edges=1),
        diff_local_row(1, outside_diff_edges=1),
    )

    assert [key for _, key, _ in _check(*rows)] == ["o__r#1", "o__r#2"]


def test_the_language_summary_counts_the_rows_and_the_merge_methods() -> None:
    rows = (
        diff_local_row(1),
        _partial(2, merge_method=MergeMethod.MERGE),
        failed_diff_local_row(3),
        diff_local_row(4, outside_diff_edges=3),
    )

    [summary] = language_summaries(rows)

    assert summary.language is Language.PYTHON
    assert (summary.sampled, summary.measured, summary.failed) == (4, 3, 1)
    assert summary.mean_agreement == round((1 + 0.5 + 1) / 3, 4)
    assert summary.min_agreement == 0.5
    assert (summary.pull_requests_outside_diff, summary.edges_outside_diff) == (1, 3)
    assert dict(summary.merge_methods) == {
        MergeMethod.MERGE: 1,
        MergeMethod.SQUASH: 3,
        MergeMethod.REBASE: 0,
        MergeMethod.UNKNOWN: 0,
    }


def test_the_repository_summary_gives_the_diff_list_agreement() -> None:
    rows = (
        diff_local_row(1),
        diff_local_row(2, file_list_matches=False),
        failed_diff_local_row(3),
        diff_local_row(4, "o/other"),
    )

    summaries = repository_summaries(rows)

    assert [(s.repo_id.value, s.measured, s.list_matches) for s in summaries] == [
        ("o__other", 1, 1),
        ("o__r", 2, 1),
    ]
    assert [s.list_agreement for s in summaries] == [1.0, 0.5]
