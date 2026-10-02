import pytest

from revarq.application.pull_request_delta import (
    missing_modules,
    pull_request_delta,
    touched_instability,
)
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request_record import PullRequestRecord
from tests.fakes.contract_builders import pull_request_record, sha

_LAYOUT = ModuleLayout({"a": "a", "b": "b", "c": "c"})
_SMALLER_LAYOUT = ModuleLayout({"a": "a", "b": "b"})


def _pr(*touched: str) -> PullRequestRecord:
    return pull_request_record(
        7,
        parent_sha=sha("1"),
        merge_commit_sha=sha("2"),
        touched_modules=touched,
        touched_module_count=len(touched),
        total_modules=3,
    )


def test_ok_averages_instability_of_the_touched_modules_on_both_sides() -> None:
    # pré: a->b => I(a)=1, I(b)=0; pós: a->b, a->c, c->b => I(a)=1, I(b)=0, I(c)=0.5
    pre = (FileEdge("a/x.py", "b/y.py"),)
    pos = (*pre, FileEdge("a/x.py", "c/z.py"), FileEdge("c/z.py", "b/y.py"))

    result = pull_request_delta(_pr("a", "c"), pre, pos, _LAYOUT, _LAYOUT)

    assert result.status is CalculationStatus.OK
    assert (result.repo_id, result.pr_id) == (_pr("a").repo_id, 7)
    assert (result.sha_pre, result.sha_pos) == (sha("1"), sha("2"))
    assert result.asi_pre == 1.0
    assert result.asi_pos == pytest.approx(0.75)
    assert result.delta_i == pytest.approx(-0.25)
    assert result.delta_relative == pytest.approx(0.125)


def test_modules_without_instability_are_left_out_of_the_mean() -> None:
    pre = (FileEdge("a/x.py", "b/y.py"),)

    result = pull_request_delta(_pr("a", "c"), pre, pre, _LAYOUT, _LAYOUT)

    assert result.asi_pre == 1.0
    assert result.asi_pos == 1.0
    assert result.delta_i == 0.0
    assert result.delta_relative == 0.0


def test_fails_when_no_touched_module_has_instability_before() -> None:
    pos = (FileEdge("a/x.py", "b/y.py"),)

    result = pull_request_delta(_pr("c"), (), pos, _LAYOUT, _LAYOUT)

    assert result.status is CalculationStatus.FAILURE
    assert (result.asi_pre, result.asi_pos, result.delta_i, result.delta_relative) == (
        None,
        None,
        None,
        None,
    )
    assert (result.sha_pre, result.sha_pos) == (sha("1"), sha("2"))


def test_fails_when_no_touched_module_has_instability_after() -> None:
    pre = (FileEdge("a/x.py", "b/y.py"),)

    result = pull_request_delta(_pr("a"), pre, (), _LAYOUT, _LAYOUT)

    assert result.status is CalculationStatus.FAILURE


def test_fails_when_the_touched_module_is_missing_from_one_layout() -> None:
    edges = (FileEdge("a/x.py", "b/y.py"),)

    result = pull_request_delta(_pr("c"), edges, edges, _SMALLER_LAYOUT, _LAYOUT)

    assert result.status is CalculationStatus.FAILURE


def test_a_module_present_on_one_side_only_counts_on_that_side() -> None:
    edges = (FileEdge("a/x.py", "b/y.py"), FileEdge("c/z.py", "b/y.py"))

    result = pull_request_delta(_pr("a", "c"), edges[:1], edges, _SMALLER_LAYOUT, _LAYOUT)

    assert result.status is CalculationStatus.OK
    assert result.asi_pre == 1.0
    assert result.asi_pos == 1.0


def test_missing_modules_lists_the_touched_modules_the_layout_lacks() -> None:
    assert missing_modules(_pr("a", "c"), _SMALLER_LAYOUT) == ("c",)
    assert missing_modules(_pr("a", "b"), _SMALLER_LAYOUT) == ()


def test_touched_instability_is_the_mean_over_the_modules_with_instability() -> None:
    edges = (FileEdge("a/x.py", "b/y.py"),)

    assert touched_instability(_pr("a", "b", "c"), edges, _LAYOUT) == 0.5
    assert touched_instability(_pr("c"), edges, _LAYOUT) is None
