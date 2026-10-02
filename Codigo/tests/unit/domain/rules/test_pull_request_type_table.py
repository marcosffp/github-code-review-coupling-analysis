import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.rules.pull_request_type_table import (
    DEFAULT_PR_TYPE_TABLE,
    PullRequestTypeTable,
)


def test_values_are_stored_lowercase() -> None:
    table = PullRequestTypeTable(
        title_prefixes={PullRequestType.FEAT: ("Feat", "FEATURE")},
        labels={PullRequestType.FIX: ("BUG",)},
    )

    assert table.title_prefixes[PullRequestType.FEAT] == ("feat", "feature")
    assert table.labels[PullRequestType.FIX] == ("bug",)


def test_other_in_title_prefixes_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        PullRequestTypeTable(title_prefixes={PullRequestType.OTHER: ("misc",)}, labels={})


def test_other_in_labels_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        PullRequestTypeTable(title_prefixes={}, labels={PullRequestType.OTHER: ("misc",)})


def test_duplicate_prefix_between_types_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        PullRequestTypeTable(
            title_prefixes={
                PullRequestType.FEAT: ("feat",),
                PullRequestType.FIX: ("Feat",),
            },
            labels={},
        )


def test_duplicate_label_between_types_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        PullRequestTypeTable(
            title_prefixes={},
            labels={PullRequestType.CHORE: ("x",), PullRequestType.FIX: ("x",)},
        )


def test_same_term_as_prefix_and_label_of_same_type_is_allowed() -> None:
    table = PullRequestTypeTable(
        title_prefixes={PullRequestType.FIX: ("fix",)},
        labels={PullRequestType.FIX: ("fix",)},
    )

    assert table.labels[PullRequestType.FIX] == ("fix",)


def test_exposed_mappings_are_immutable() -> None:
    table = PullRequestTypeTable(title_prefixes={PullRequestType.FEAT: ("feat",)}, labels={})

    with pytest.raises(TypeError):
        table.title_prefixes[PullRequestType.FIX] = ("fix",)  # type: ignore[index]


def test_default_table_is_valid_and_has_expected_terms() -> None:
    prefixes = DEFAULT_PR_TYPE_TABLE.title_prefixes
    labels = DEFAULT_PR_TYPE_TABLE.labels

    assert prefixes[PullRequestType.FEAT] == ("feat", "feature")
    assert prefixes[PullRequestType.FIX] == ("fix", "bugfix", "hotfix", "bug")
    assert prefixes[PullRequestType.REFACTOR] == ("refactor", "refactoring", "perf")
    assert prefixes[PullRequestType.CHORE] == (
        "chore",
        "build",
        "ci",
        "deps",
        "style",
        "test",
        "docs",
    )
    assert "enhancement" in labels[PullRequestType.FEAT]
    assert "dependencies" in labels[PullRequestType.CHORE]
    assert PullRequestType.OTHER not in prefixes
    assert PullRequestType.OTHER not in labels
