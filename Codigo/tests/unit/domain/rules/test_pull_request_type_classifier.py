import pytest

from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.rules.pull_request_type_classifier import PullRequestTypeClassifier
from revarq.domain.rules.pull_request_type_table import (
    DEFAULT_PR_TYPE_TABLE,
    PullRequestTypeTable,
)


def _classify(title: str, labels: list[str] | None = None) -> PullRequestType:
    return PullRequestTypeClassifier(DEFAULT_PR_TYPE_TABLE).classify(title, labels or [])


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("feat: x", PullRequestType.FEAT),
        ("Fix(core): y", PullRequestType.FIX),
        ("[refactor] z", PullRequestType.REFACTOR),
        ("feat!: breaking", PullRequestType.FEAT),
        ("fixture update", PullRequestType.OTHER),
        ("  CHORE: spaced", PullRequestType.CHORE),
        ("docs update readme", PullRequestType.CHORE),
        ("feature: long form", PullRequestType.FEAT),
        ("feat", PullRequestType.FEAT),
        ("fix", PullRequestType.FIX),
        ("[fix]", PullRequestType.FIX),
        ("fix/login", PullRequestType.FIX),
        ("feature/foo", PullRequestType.FEAT),
        ("fixture", PullRequestType.OTHER),
        ("", PullRequestType.OTHER),
        ("Add something", PullRequestType.OTHER),
    ],
)
def test_title_classification(title: str, expected: PullRequestType) -> None:
    assert _classify(title) == expected


def test_label_is_used_when_title_does_not_match() -> None:
    assert _classify("Improve things", ["bug"]) == PullRequestType.FIX


def test_title_takes_precedence_over_labels() -> None:
    assert _classify("chore: x", ["bug"]) == PullRequestType.CHORE


def test_labels_match_case_insensitively_and_exactly() -> None:
    assert _classify("Improve", ["Enhancement"]) == PullRequestType.FEAT
    assert _classify("Improve", ["bugs"]) == PullRequestType.OTHER


def test_first_type_in_enum_order_wins_among_labels() -> None:
    assert _classify("Improve", ["dependencies", "bug"]) == PullRequestType.FIX


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("type: bug", PullRequestType.FIX),
        ("kind/bug", PullRequestType.FIX),
        ("  Type:Enhancement ", PullRequestType.FEAT),
        ("area/type: bug", PullRequestType.FIX),
        ("kind/question", PullRequestType.OTHER),
        ("bug:", PullRequestType.OTHER),
    ],
)
def test_scoped_labels_are_normalized(label: str, expected: PullRequestType) -> None:
    assert _classify("Improve", [label]) == expected


def test_enum_order_is_used_regardless_of_table_insertion_order() -> None:
    table = PullRequestTypeTable(
        title_prefixes={},
        labels={PullRequestType.CHORE: ("x",), PullRequestType.FEAT: ("y",)},
    )

    assert PullRequestTypeClassifier(table).classify("t", ["x", "y"]) == PullRequestType.FEAT


def test_nothing_matches_gives_other() -> None:
    assert _classify("Improve", ["question"]) == PullRequestType.OTHER
