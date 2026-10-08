import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.analysis_input import AnalysisInput
from revarq.domain.models.language import Language
from tests.fakes.analysis_builders import pr_metrics, release_metrics_record
from tests.fakes.contract_builders import pull_request_record, repo

_LANGUAGES = {
    repo("o/ts-b"): Language.TYPESCRIPT,
    repo("o/py"): Language.PYTHON,
    repo("o/ts-a"): Language.TYPESCRIPT,
}


def _input(**overrides: object) -> AnalysisInput:
    values: dict[str, object] = {
        "language_of": _LANGUAGES,
        "pr_metrics": (
            pr_metrics(2, "o/py"),
            pr_metrics(2, "o/ts-b"),
            pr_metrics(1, "o/ts-b"),
            pr_metrics(1, "o/ts-a"),
        ),
        "release_metrics": (
            release_metrics_record(1, "o/py"),
            release_metrics_record(0, "o/ts-b"),
            release_metrics_record(0, "o/py"),
        ),
        "pull_requests": (pull_request_record(1, "o/ts-a"),),
    }
    values.update(overrides)
    return AnalysisInput(**values)  # type: ignore[arg-type]


def test_languages_are_sorted_and_unique() -> None:
    assert _input().languages() == (Language.PYTHON, Language.TYPESCRIPT)


def test_languages_include_those_without_any_pull_request() -> None:
    data = _input(pr_metrics=(), release_metrics=(), pull_requests=())

    assert data.languages() == (Language.PYTHON, Language.TYPESCRIPT)


def test_general_scope_returns_every_pull_request_ordered_by_repository_and_id() -> None:
    keys = [(m.repo_id.value, m.pr_id) for m in _input().pr_metrics_of(None)]

    assert keys == [("o__py", 2), ("o__ts-a", 1), ("o__ts-b", 1), ("o__ts-b", 2)]


def test_language_scope_filters_pull_requests() -> None:
    keys = [(m.repo_id.value, m.pr_id) for m in _input().pr_metrics_of(Language.TYPESCRIPT)]

    assert keys == [("o__ts-a", 1), ("o__ts-b", 1), ("o__ts-b", 2)]


def test_scope_without_pull_requests_is_empty() -> None:
    data = _input(pr_metrics=(pr_metrics(1, "o/ts-a"),))

    assert data.pr_metrics_of(Language.PYTHON) == ()


def test_release_metrics_are_filtered_and_ordered_by_repository_and_release() -> None:
    data = _input()

    general = [(m.repo_id.value, m.release_index.position) for m in data.release_metrics_of(None)]
    python = [
        (m.repo_id.value, m.release_index.position)
        for m in data.release_metrics_of(Language.PYTHON)
    ]

    assert general == [("o__py", 0), ("o__py", 1), ("o__ts-b", 0)]
    assert python == [("o__py", 0), ("o__py", 1)]


def test_language_of_repository_is_looked_up() -> None:
    assert _input().language_for(repo("o/py")) is Language.PYTHON


@pytest.mark.parametrize(
    "overrides",
    [
        {"pr_metrics": (pr_metrics(1, "o/unknown"),)},
        {"release_metrics": (release_metrics_record(0, "o/unknown"),)},
        {"pull_requests": (pull_request_record(1, "o/unknown"),)},
    ],
    ids=["pr-metrics", "release-metrics", "pull-requests"],
)
def test_repository_without_a_known_language_is_a_contract_violation(
    overrides: dict[str, object],
) -> None:
    with pytest.raises(ContractViolation):
        _input(**overrides)


def test_language_lookup_of_unknown_repository_is_a_contract_violation() -> None:
    with pytest.raises(ContractViolation):
        _input().language_for(repo("o/unknown"))


def test_duplicated_pull_request_metrics_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        _input(pr_metrics=(pr_metrics(1, "o/py"), pr_metrics(1, "o/py")))


def test_duplicated_release_metrics_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        _input(
            release_metrics=(release_metrics_record(0, "o/py"), release_metrics_record(0, "o/py"))
        )
